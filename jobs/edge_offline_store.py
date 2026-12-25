"""SQLite FULL/WAL outbox, rolling float32 samples and node-local state.

One writer per node. Pending clinical events never evicted by rolling retention.
"""
import hashlib
import json
import math
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone

import numpy as np


def encoded(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode()


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Timezone-aware time required")
    return dt.astimezone(timezone.utc).timestamp()


def iso(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat()


class EdgeOfflineStore:
    def __init__(self, db_path, raw_retention_seconds=86400, raw_capacity_bytes=512*1024*1024):
        if raw_retention_seconds<=0 or raw_capacity_bytes<=0:
            raise ValueError("Raw retention and capacity must be positive")
        self.db_path = db_path
        self.raw_retention_seconds = raw_retention_seconds
        self.raw_capacity_bytes = raw_capacity_bytes
        os.makedirs(os.path.dirname(db_path) or ".", mode=0o700, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()
        os.chmod(db_path, 0o600)
        directory = os.path.abspath(os.path.dirname(db_path) or ".")
        while True:
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            parent = os.path.dirname(directory)
            if parent == directory:
                break
            directory = parent

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=5)
        conn.execute("PRAGMA synchronous=FULL")
        return conn

    def _init_schema(self):
        with self._lock, self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS pending_events(id INTEGER PRIMARY KEY AUTOINCREMENT, endpoint TEXT NOT NULL, payload_json TEXT NOT NULL, created_at REAL NOT NULL)")
            cols = {r[1] for r in db.execute("PRAGMA table_info(pending_events)")}
            for name, declaration in {"event_id": "TEXT", "state": "TEXT NOT NULL DEFAULT 'pending'", "attempts": "INTEGER NOT NULL DEFAULT 0", "next_retry": "REAL NOT NULL DEFAULT 0", "last_error": "TEXT", "ack_json": "TEXT"}.items():
                if name not in cols:
                    db.execute(f"ALTER TABLE pending_events ADD COLUMN {name} {declaration}")
            for row_id, payload in db.execute("SELECT id,payload_json FROM pending_events WHERE event_id IS NULL").fetchall():
                try:
                    value = json.loads(payload)
                    trustworthy = isinstance(value, dict) and all(value.get(k) is not None for k in ("event_id", "session_id", "sampled_at", "sequence"))
                    trustworthy = trustworthy and isinstance(value["sampled_at"], str) and isinstance(value["event_id"], str) and type(value["sequence"]) is int
                    if trustworthy:
                        timestamp(value["sampled_at"])
                except (ValueError, TypeError):
                    trustworthy = False
                if trustworthy:
                    prior = db.execute("SELECT id FROM pending_events WHERE event_id=? AND id!=?", (value["event_id"], row_id)).fetchone()
                    if prior:
                        db.execute("UPDATE pending_events SET state='quarantine',last_error='legacy_duplicate_identity' WHERE id IN (?,?)", (prior[0], row_id))
                    else:
                        db.execute("UPDATE pending_events SET event_id=? WHERE id=?", (value["event_id"], row_id))
                else:
                    db.execute("UPDATE pending_events SET state='quarantine',last_error='legacy_reconciliation_required' WHERE id=?", (row_id,))
            duplicates = db.execute("SELECT event_id FROM pending_events WHERE event_id IS NOT NULL GROUP BY event_id HAVING COUNT(*)>1").fetchall()
            for (identity,) in duplicates:
                db.execute("UPDATE pending_events SET event_id=NULL,state='quarantine',last_error='legacy_duplicate_identity' WHERE event_id=?", (identity,))
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_local_event ON pending_events(event_id)")
            db.execute("CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS packets(packet_id TEXT PRIMARY KEY,fingerprint TEXT NOT NULL,session_id TEXT NOT NULL,sequence INTEGER NOT NULL, UNIQUE(session_id,sequence))")
            db.execute("CREATE TABLE IF NOT EXISTS raw_packets(packet_id TEXT PRIMARY KEY,session_id TEXT NOT NULL,sequence INTEGER NOT NULL,start REAL NOT NULL,end REAL NOT NULL,samples BLOB NOT NULL,metadata TEXT NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS ix_raw_session_time ON raw_packets(session_id,start)")
            db.execute("CREATE TABLE IF NOT EXISTS poison(id INTEGER PRIMARY KEY, fingerprint TEXT UNIQUE NOT NULL,body BLOB NOT NULL,reason TEXT NOT NULL,created_at REAL NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS source_failures(fingerprint TEXT PRIMARY KEY,session_id TEXT NOT NULL,start REAL NOT NULL,end REAL NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS snapshots(request_id TEXT PRIMARY KEY,state TEXT NOT NULL,event_id TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS counters(session_id TEXT NOT NULL,stream TEXT NOT NULL,next_sequence INTEGER NOT NULL,PRIMARY KEY(session_id,stream))")

    def get_state(self, key, default=None):
        with self._lock, self._connect() as db:
            row = db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    @staticmethod
    def _state(db, key, value):
        db.execute("INSERT INTO state VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, encoded(value).decode()))

    def set_state(self, key, value):
        with self._lock, self._connect() as db:
            self._state(db, key, value)

    def add_bytes(self, count, kind="durable", session=None):
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for key in ("uplink_attempt_bytes", f"{kind}_attempt_bytes") + ((f"session_bytes:{session}",) if session else ()):
                row = db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
                self._state(db, key, (json.loads(row[0]) if row else 0)+count)

    @staticmethod
    def _enqueue(db, endpoint, payload, identity=None):
        identity = identity or payload.get("event_id")
        text = encoded(payload).decode()
        prior = db.execute("SELECT id,endpoint,payload_json,state FROM pending_events WHERE event_id=?", (identity,)).fetchone() if identity else None
        if prior:
            previous = json.loads(prior[2])
            clinical = lambda value: {k:v for k,v in value.items() if k!="synced_from_offline"}
            if prior[1] != endpoint or clinical(previous) != clinical(payload):
                raise ValueError("Local event identity conflict")
            if prior[3]=="pending" and payload.get("synced_from_offline") and not previous.get("synced_from_offline"):
                db.execute("UPDATE pending_events SET payload_json=? WHERE id=?", (encoded({**previous, "synced_from_offline": True}).decode(), prior[0]))
            return prior[0]
        state = "pending" if identity and ((payload.get("session_id") and payload.get("sampled_at")) or endpoint.endswith("/missing")) else "quarantine"
        return db.execute("INSERT INTO pending_events(endpoint,payload_json,created_at,event_id,state,last_error) VALUES(?,?,?,?,?,?)", (endpoint, text, time.time(), identity, state, "legacy_reconciliation_required" if state == "quarantine" else None)).lastrowid

    def enqueue(self, endpoint, payload):
        with self._lock, self._connect() as db:
            return self._enqueue(db, endpoint, payload)

    def count(self):
        with self._lock, self._connect() as db:
            return db.execute("SELECT COUNT(*) FROM pending_events WHERE state!='committed'").fetchone()[0]

    def counts(self):
        with self._lock, self._connect() as db:
            result = {"pending": 0, "quarantine": 0, "committed": 0}
            result.update(dict(db.execute("SELECT state,COUNT(*) FROM pending_events GROUP BY state")))
            result["retry"] = db.execute("SELECT COUNT(*) FROM pending_events WHERE state='pending' AND attempts>0").fetchone()[0]
            result["poison"] = db.execute("SELECT COUNT(*) FROM poison").fetchone()[0]
            return result

    def peek_batch(self, limit=20):
        with self._lock, self._connect() as db:
            rows = db.execute("SELECT id,endpoint,payload_json FROM pending_events WHERE state='pending' AND next_retry<=? ORDER BY id LIMIT ?", (time.time(), limit)).fetchall()
        return [(r[0], r[1], json.loads(r[2])) for r in rows]

    @staticmethod
    def _mark_recovered(db, row_id, payload):
        if payload.get("event_id") and payload.get("session_id") and not payload.get("synced_from_offline"):
            db.execute("UPDATE pending_events SET payload_json=? WHERE id=?", (encoded({**payload, "synced_from_offline": True}).decode(), row_id))

    def mark_recovered(self):
        """Pending canonical events predate this worker; only delivery marker may change."""
        with self._lock, self._connect() as db:
            for row_id, payload in db.execute("SELECT id,payload_json FROM pending_events WHERE state='pending'").fetchall():
                self._mark_recovered(db, row_id, json.loads(payload))

    def failed(self, row_id, reason, terminal=False):
        with self._lock, self._connect() as db:
            attempts, payload = db.execute("SELECT attempts,payload_json FROM pending_events WHERE id=?", (row_id,)).fetchone()
            attempts += 1
            if not terminal:
                self._mark_recovered(db, row_id, json.loads(payload))
            db.execute("UPDATE pending_events SET attempts=?,next_retry=?,last_error=?,state=? WHERE id=?", (attempts, time.time()+min(300, 2**min(attempts, 9)), reason, "quarantine" if terminal else "pending", row_id))

    def acknowledge(self, row_id, response):
        with self._lock, self._connect() as db:
            db.execute("UPDATE pending_events SET state='committed',ack_json=?,last_error=NULL WHERE id=?", (encoded(response).decode(), row_id))
            if response.get("state") in ("ready", "missing"):
                db.execute("UPDATE snapshots SET state=? WHERE event_id=(SELECT event_id FROM pending_events WHERE id=?)", (response["state"], row_id))

    def delete_ids(self, ids):
        if ids:
            with self._lock, self._connect() as db:
                db.executemany("DELETE FROM pending_events WHERE id=?", [(i,) for i in ids])

    def isolate(self, body, reason, failure=None):
        with self._lock, self._connect() as db:
            fingerprint = hashlib.sha256(body).hexdigest()
            db.execute("INSERT OR IGNORE INTO poison(fingerprint,body,reason,created_at) VALUES(?,?,?,?)", (fingerprint, body, reason, time.time()))
            if failure:
                db.execute("INSERT OR IGNORE INTO source_failures VALUES(?,?,?,?)", (fingerprint, *failure))

    def source_failed(self, session, start, end):
        with self._lock, self._connect() as db:
            return bool(db.execute("SELECT 1 FROM source_failures WHERE session_id=? AND start<? AND end>? LIMIT 1", (session, end, start)).fetchone())

    def packet_seen(self, packet, body):
        with self._lock, self._connect() as db:
            row = db.execute("SELECT packet_id,fingerprint FROM packets WHERE packet_id=? OR (session_id=? AND sequence=?)", (packet["packet_id"], packet["session_id"], packet["sequence"])).fetchone()
            start = timestamp(packet["sampled_at"])
            overlap = db.execute("SELECT 1 FROM raw_packets WHERE session_id=? AND start<? AND end>? LIMIT 1", (packet["session_id"], start+len(packet["samples"])/360-2e-6, start+2e-6)).fetchone() if not row else None
        if row and row != (packet["packet_id"], hashlib.sha256(body).hexdigest()):
            raise ValueError("Packet identity conflict")
        if overlap:
            raise ValueError("Packet source interval conflicts")
        return row is not None

    def persist_packet(self, packet, body, events, latest_alert=None, preview=None):
        start = timestamp(packet["sampled_at"])
        sample_bytes = np.asarray(packet["samples"], dtype="<f4").tobytes()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM packets WHERE packet_id=?", (packet["packet_id"],)).fetchone():
                return
            db.execute("DELETE FROM raw_packets WHERE end<=?", (time.time()-self.raw_retention_seconds,))
            used = db.execute("SELECT COALESCE(SUM(length(samples)),0) FROM raw_packets").fetchone()[0]
            if used+len(sample_bytes) > self.raw_capacity_bytes:
                raise OSError("Raw rolling capacity exceeded; broker entry retained")
            db.execute("INSERT INTO raw_packets VALUES(?,?,?,?,?,?,?)", (packet["packet_id"], packet["session_id"], packet["sequence"], start, start+len(packet["samples"])/360, sample_bytes, encoded({k:v for k,v in packet.items() if k != "samples"}).decode()))
            for endpoint, payload in events:
                self._enqueue(db, endpoint, payload)
                if endpoint.endswith("/metrics"):
                    current = db.execute("SELECT value FROM state WHERE key=?", (f"metric_bytes:{packet['session_id']}",)).fetchone()
                    self._state(db, f"metric_bytes:{packet['session_id']}", (json.loads(current[0]) if current else 0)+payload["cloud_bytes_sent"])
            db.execute("INSERT INTO packets VALUES(?,?,?,?)", (packet["packet_id"], hashlib.sha256(body).hexdigest(), packet["session_id"], packet["sequence"]))
            if latest_alert:
                self._state(db, "latest_alert", latest_alert)
                self._state(db, f"cooldown:{packet['session_id']}:{latest_alert['beat_class']}", timestamp(latest_alert["sampled_at"]))
            if preview:
                self._state(db, "latest_preview", preview)
            self._state(db, "source", {"source": packet["source"], "metadata": packet.get("metadata", {}),
                "session_id": packet["session_id"], "latest_sampled_at": packet["sampled_at"], "sequence": packet["sequence"]})
            self._state(db, "storage_error", None)

    def prune_raw(self, now=None):
        with self._lock, self._connect() as db:
            db.execute("DELETE FROM raw_packets WHERE end<=?", ((time.time() if now is None else now)-self.raw_retention_seconds,))

    def raw_state(self):
        with self._lock, self._connect() as db:
            row = db.execute("SELECT MIN(start),MAX(end),COALESCE(SUM(length(samples)),0) FROM raw_packets").fetchone()
        return {"oldest_available_at": iso(row[0]) if row[0] else None, "latest_available_at": iso(row[1]) if row[1] else None, "bytes": row[2], "capacity_bytes": self.raw_capacity_bytes, "retention_seconds": self.raw_retention_seconds}

    def read_raw(self, session, start_at, end_at):
        start, end = timestamp(start_at), timestamp(end_at)
        if not 0 < end-start <= 30:
            raise ValueError("Raw range must be at most 30 seconds")
        with self._lock, self._connect() as db:
            rows = db.execute("SELECT start,end,samples FROM raw_packets WHERE session_id=? AND end>? AND start<? ORDER BY start,sequence", (session, start, end)).fetchall()
        values, actual_start, cursor = [], None, None
        for row_start, row_end, blob in rows:
            if actual_start is None:
                left = max(0, math.floor((start-row_start)*360+1e-5))
                actual_start = row_start+left/360
                if actual_start > start:
                    return {"state": "pending", "samples": [], "gap": True}
                cursor = actual_start
            else:
                left = round((cursor-row_start)*360)
                if row_start > cursor+2e-6 or abs(row_start+left/360-cursor)>2e-6:
                    return {"state": "pending", "samples": [], "gap": True}
            data = np.frombuffer(blob, dtype="<f4")
            right = min(len(data), math.ceil((end-row_start)*360-1e-5))
            if right > left:
                values.extend(data[max(0,left):right].tolist())
                cursor = row_start+right/360
            if cursor >= end:
                return {"state": "ready", "samples": values, "sampled_at": iso(actual_start), "actual_end_at": iso(cursor), "sample_rate_hz": 360, "unit": "mV", "session_id": session}
        return {"state": "pending", "samples": [], "gap": False}

    def history(self, session, until, seconds=30, source_epoch=None):
        """Contiguous source tail only; gaps reset physiological continuity."""
        with self._lock, self._connect() as db:
            rows = db.execute("SELECT start,end,samples,metadata FROM raw_packets WHERE session_id=? AND start<? AND end>? ORDER BY start DESC", (session, until, until-seconds)).fetchall()
        parts, cursor = [], until
        for start, end, blob, metadata in rows:
            if abs(end-cursor)>2e-6 or json.loads(metadata).get("metadata", {}).get("source_epoch") != source_epoch:
                break
            parts.append(np.frombuffer(blob, dtype="<f4").tolist())
            cursor = start
        return [x for part in reversed(parts) for x in part][-int(seconds*360):]

    def queue_snapshot(self, request_id, endpoint, payload, state="queued"):
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM snapshots WHERE request_id=?", (request_id,)).fetchone():
                return
            if endpoint.endswith("/missing"):
                event_id = f"missing:{request_id}"
            else:
                event_id = f"snapshot:{request_id}"
                row = db.execute("SELECT next_sequence FROM counters WHERE session_id=? AND stream='window'", (payload["session_id"],)).fetchone()
                sequence = row[0] if row else 0
                db.execute("INSERT INTO counters VALUES(?,'window',?) ON CONFLICT(session_id,stream) DO UPDATE SET next_sequence=excluded.next_sequence", (payload["session_id"], sequence+1))
                payload = {**payload, "event_id": event_id, "sequence": sequence}
            self._enqueue(db, endpoint, payload, event_id)
            db.execute("INSERT INTO snapshots VALUES(?,?,?)", (request_id, state, event_id))

    def snapshot_state(self, request_id):
        with self._lock, self._connect() as db:
            row = db.execute("SELECT state FROM snapshots WHERE request_id=?", (request_id,)).fetchone()
        return row[0] if row else None
