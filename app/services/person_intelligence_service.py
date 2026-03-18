from __future__ import annotations

import json
import logging
import threading
import time
import uuid
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("J.A.R.V.I.S")


class PersonIntelligenceService:
    """Canonical local-first contact store for Tier 7 people memory."""

    DEFAULT_OWNER_ID = "kartavya"
    DEFAULT_CONSENT_STATE = "owner_visible"
    DEFAULT_RETENTION_CLASS = "local_persistent"
    SCHEMA_VERSION = 1

    def __init__(self, *, base_dir: Path, graph_service: Optional[Any] = None) -> None:
        self._base_dir = Path(base_dir)
        self._base_dir.mkdir(parents=True, exist_ok=True)
        self._graph_service = graph_service
        self._people_path = self._base_dir / "people.json"
        self._interactions_path = self._base_dir / "interactions.jsonl"
        self._tasks_path = self._base_dir / "tasks.json"
        self._graph_snapshot_path = self._base_dir / "graph_snapshot.json"
        self._pending_reviews_path = self._base_dir / "pending_reviews.json"
        self._audit_path = self._base_dir / "audit.jsonl"
        self._metadata_path = self._base_dir / "metadata.json"
        self._lock = threading.RLock()
        self._people: Dict[str, Dict[str, Any]] = {}
        self._tasks: List[Dict[str, Any]] = []
        self._pending_reviews: List[Dict[str, Any]] = []
        self._metadata: Dict[str, Any] = {}
        self._seen_interaction_keys: set[str] = set()
        self._integrity_warnings: List[str] = []
        self._load()

    def list_people(self, *, query: str = "", include_suppressed: bool = False, limit: int = 100) -> List[Dict[str, Any]]:
        q = (query or "").strip().lower()
        with self._lock:
            people = list(self._people.values())

        filtered = []
        for person in people:
            if person.get("suppressed") and not include_suppressed:
                continue
            if q and not self._matches_query(person, q):
                continue
            filtered.append(self._person_summary(person))

        filtered.sort(
            key=lambda item: (
                int(item.get("interaction_count", 0)),
                item.get("last_interaction_at") or "",
                item.get("canonical_name") or "",
            ),
            reverse=True,
        )
        return filtered[:limit]

    def lookup_people(self, query: str, limit: int = 8) -> List[Dict[str, Any]]:
        return self.list_people(query=query, include_suppressed=False, limit=limit)

    def get_person(self, person_id: str) -> Dict[str, Any]:
        with self._lock:
            person = self._people.get(person_id)
            if not person:
                raise KeyError(person_id)
            payload = json.loads(json.dumps(person))
            payload["review_required"] = self._has_pending_review_locked(person_id)
            payload["identifier_verified"] = self._is_identifier_verified_locked(person)
            return payload

    def get_person_interactions(self, person_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        self.get_person(person_id)
        interactions: List[Dict[str, Any]] = []
        if not self._interactions_path.exists():
            return interactions
        try:
            with self._interactions_path.open("r", encoding="utf-8") as handle:
                for raw_line in handle:
                    raw_line = raw_line.strip()
                    if not raw_line:
                        continue
                    payload = json.loads(raw_line)
                    if person_id in (payload.get("person_ids") or []):
                        interactions.append(payload)
        except Exception as exc:
            logger.warning("Failed to read social interactions: %s", exc)
            return []
        interactions.sort(key=lambda item: item.get("timestamp") or "", reverse=True)
        return interactions[:limit]

    def get_person_audit(self, person_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        self.get_person(person_id)
        if not self._audit_path.exists():
            return []
        rows: List[Dict[str, Any]] = []
        try:
            with self._audit_path.open("r", encoding="utf-8") as handle:
                for raw_line in handle:
                    raw_line = raw_line.strip()
                    if not raw_line:
                        continue
                    payload = json.loads(raw_line)
                    if person_id in (payload.get("person_ids") or []):
                        rows.append(payload)
        except Exception as exc:
            logger.warning("Failed to read social audit log: %s", exc)
            return []
        rows.sort(key=lambda item: item.get("timestamp") or "", reverse=True)
        return rows[:limit]

    def export_person(self, person_id: str) -> Dict[str, Any]:
        person = self.get_person(person_id)
        interactions = self.get_person_interactions(person_id, limit=500)
        with self._lock:
            tasks = [json.loads(json.dumps(task)) for task in self._tasks if task.get("person_id") == person_id]
            reviews = [
                json.loads(json.dumps(review))
                for review in self._pending_reviews
                if person_id in {review.get("candidate_person_id"), review.get("existing_person_id")}
            ]
        return {
            "generated_at": self._now(),
            "person": person,
            "interactions": interactions,
            "tasks": tasks,
            "reviews": reviews,
            "audit": self.get_person_audit(person_id, limit=500),
        }

    def get_store_health(self) -> Dict[str, Any]:
        with self._lock:
            person_count = len(self._people)
            review_backlog = sum(1 for review in self._pending_reviews if review.get("status") == "pending")
            blocked_count = sum(1 for person_id in self._people if self._has_pending_review_locked(person_id))
            metadata = json.loads(json.dumps(self._metadata))
            warnings = list(self._integrity_warnings)
        return {
            "schema_version": metadata.get("schema_version", self.SCHEMA_VERSION),
            "updated_at": metadata.get("updated_at", ""),
            "review_backlog_count": review_backlog,
            "blocked_people_count": blocked_count,
            "person_count": person_count,
            "interaction_count": len(self._seen_interaction_keys),
            "integrity_ok": len(warnings) == 0,
            "warnings": warnings,
        }

    def rebuild_derived_state(self) -> Dict[str, Any]:
        with self._lock:
            self._save_graph_snapshot_locked()
            self._metadata["updated_at"] = self._now()
            self._metadata["last_rebuild_at"] = self._metadata["updated_at"]
            self._save_metadata_locked()
        return self.get_store_health()

    def list_review_queue(self, *, status: str = "pending") -> List[Dict[str, Any]]:
        wanted = (status or "pending").strip().lower()
        with self._lock:
            reviews = [json.loads(json.dumps(item)) for item in self._pending_reviews if not wanted or str(item.get("status") or "").lower() == wanted]
        reviews.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return reviews

    def resolve_review_candidate(
        self,
        review_id: str,
        *,
        action: str,
        target_person_id: str = "",
        reason: str = "",
        actor: str = "jarvis",
    ) -> Dict[str, Any]:
        normalized_action = (action or "").strip().lower()
        if normalized_action not in {"merge", "dismiss", "suppress_candidate"}:
            raise ValueError("Unsupported review action")

        follow_up: Optional[Tuple[str, str, str]] = None
        with self._lock:
            review = next((item for item in self._pending_reviews if item.get("review_id") == review_id), None)
            if not review:
                raise KeyError(review_id)
            if review.get("status") != "pending":
                return json.loads(json.dumps(review))

            review["status"] = normalized_action if normalized_action != "suppress_candidate" else "resolved"
            review["resolution"] = normalized_action
            review["resolution_reason"] = reason.strip()
            review["resolved_at"] = self._now()
            review["updated_at"] = review["resolved_at"]
            if target_person_id:
                review["target_person_id"] = target_person_id
            self._save_pending_reviews_locked()
            self._record_audit_locked(
                action="review_resolved",
                person_ids=[value for value in [review.get("candidate_person_id"), review.get("existing_person_id"), target_person_id] if value],
                actor=actor,
                details={"review_id": review_id, "resolution": normalized_action, "reason": reason.strip()},
            )
            if normalized_action == "merge":
                follow_up = (
                    target_person_id or str(review.get("existing_person_id") or ""),
                    str(review.get("candidate_person_id") or ""),
                    reason.strip() or f"resolved review {review_id}",
                )
            elif normalized_action == "suppress_candidate":
                follow_up = ("suppress", str(review.get("candidate_person_id") or ""), reason.strip() or f"resolved review {review_id}")

        if follow_up:
            if follow_up[0] == "suppress":
                person = self.suppress_person(follow_up[1], suppressed=True, reason=follow_up[2], actor=actor)
                return {"review": self._get_review(review_id), "person": person}
            person = self.merge_people(follow_up[0], follow_up[1], reason=follow_up[2], actor=actor)
            return {"review": self._get_review(review_id), "person": person}
        return {"review": self._get_review(review_id)}

    def get_social_brief(self, *, person_id: Optional[str] = None, query: str = "") -> Dict[str, Any]:
        person = None
        if person_id:
            person = self.get_person(person_id)
        elif query:
            matches = self.lookup_people(query, limit=1)
            if matches:
                person = self.get_person(matches[0]["person_id"])

        if not person:
            return {"person": None, "brief": "", "open_loops": []}

        open_loops = [task for task in self._tasks if task.get("person_id") == person["person_id"] and not task.get("resolved")]
        lines = [f"{person.get('canonical_name', 'Unknown person')} is tagged as {person.get('relationship_to_user', 'unknown')}."]
        if person.get("recent_interaction_summary"):
            lines.append(f"Recent context: {person['recent_interaction_summary']}")
        if person.get("preferences"):
            lines.append(f"Preferences: {', '.join(person['preferences'][:3])}.")
        if person.get("emotional_tone"):
            lines.append(f"Tone guidance: {person['emotional_tone']}.")
        if open_loops:
            lines.append("Open loops: " + "; ".join(task.get("title", "") for task in open_loops[:3]) + ".")
        return {
            "person": self._person_summary(person),
            "brief": " ".join(part.strip() for part in lines if part).strip(),
            "open_loops": open_loops[:5],
        }

    def build_person_context_for_text(self, text: str, *, max_people: int = 2) -> str:
        lowered = (text or "").lower()
        with self._lock:
            candidates = []
            for person in self._people.values():
                if person.get("suppressed"):
                    continue
                if self._has_pending_review_locked(person["person_id"]):
                    continue
                names = [str(person.get("canonical_name") or "")] + [str(alias) for alias in person.get("aliases", [])]
                if any(name and name.lower() in lowered for name in names):
                    candidates.append(self._person_summary(person))
        matches = candidates[:max_people] or self.lookup_people(text, limit=max_people)
        if not matches:
            return ""
        parts: List[str] = []
        for item in matches:
            person = self.get_person(item["person_id"])
            line = f"{person.get('canonical_name', 'Unknown')} ({person.get('relationship_to_user', 'unknown')})"
            recent = person.get("recent_interaction_summary") or ""
            if recent:
                line += f": {recent}"
            if person.get("emotional_tone"):
                line += f" Tone: {person['emotional_tone']}."
            parts.append(line[:240])
        return "[PEOPLE CONTEXT]\n- " + "\n- ".join(parts)

    def ingest_interaction(self, interaction: Dict[str, Any]) -> Dict[str, Any]:
        payload = dict(interaction)
        payload["owner_id"] = str(payload.get("owner_id") or self.DEFAULT_OWNER_ID)
        payload["timestamp"] = str(payload.get("timestamp") or self._now())
        payload["consent_state"] = str(payload.get("consent_state") or self.DEFAULT_CONSENT_STATE)
        payload["retention_class"] = str(payload.get("retention_class") or self.DEFAULT_RETENTION_CLASS)
        payload["confidence"] = max(0.0, min(1.0, float(payload.get("confidence") or 0.7)))
        payload["idempotency_key"] = str(payload.get("idempotency_key") or self._build_idempotency_key(payload))

        with self._lock:
            if payload["idempotency_key"] in self._seen_interaction_keys:
                return {"person_ids": [], "people": [], "review_ids": [], "duplicate": True}

        participants = list(payload.get("participants") or [])
        promises = list(payload.get("promises_or_followups") or [])
        person_ids: List[str] = []
        touched_people: List[Dict[str, Any]] = []
        created_reviews: List[str] = []

        with self._lock:
            for participant in participants:
                person, review_ids = self._upsert_participant_locked(participant, payload)
                created_reviews.extend(review_ids)
                if not person:
                    continue
                if person["person_id"] not in person_ids:
                    person_ids.append(person["person_id"])
                touched_people.append(self._person_summary(person))
            self._append_interaction_locked(payload, person_ids)
            self._sync_tasks_locked(person_ids, promises, payload["timestamp"], payload)
            self._save_people_locked()
            self._save_tasks_locked()
            self._save_pending_reviews_locked()
            self._save_graph_snapshot_locked()

        return {"person_ids": person_ids, "people": touched_people, "review_ids": created_reviews}

    def merge_people(self, primary_id: str, duplicate_id: str, *, reason: str = "", actor: str = "jarvis") -> Dict[str, Any]:
        if primary_id == duplicate_id:
            return self.get_person(primary_id)
        with self._lock:
            primary = self._people.get(primary_id)
            duplicate = self._people.get(duplicate_id)
            if not primary or not duplicate:
                raise KeyError("Person not found")
            primary["aliases"] = sorted({*primary.get("aliases", []), duplicate.get("canonical_name", ""), *duplicate.get("aliases", [])} - {""})
            primary["phones"] = sorted(set(primary.get("phones", []) + duplicate.get("phones", [])))
            primary["emails"] = sorted(set(primary.get("emails", []) + duplicate.get("emails", [])))
            primary["handles"] = sorted(set(primary.get("handles", []) + duplicate.get("handles", [])))
            primary["preferences"] = sorted(set(primary.get("preferences", []) + duplicate.get("preferences", [])))
            primary["source_refs"] = sorted(set(primary.get("source_refs", []) + duplicate.get("source_refs", [])))
            primary["observed_facts"] = self._merge_fact_lists(primary.get("observed_facts", []), duplicate.get("observed_facts", []))
            primary["inferred_traits"] = self._merge_fact_lists(primary.get("inferred_traits", []), duplicate.get("inferred_traits", []))
            primary["interaction_count"] = int(primary.get("interaction_count", 0)) + int(duplicate.get("interaction_count", 0))
            primary["last_interaction_at"] = max(primary.get("last_interaction_at") or "", duplicate.get("last_interaction_at") or "")
            if duplicate.get("recent_interaction_summary") and not primary.get("recent_interaction_summary"):
                primary["recent_interaction_summary"] = duplicate["recent_interaction_summary"]
            primary["updated_at"] = self._now()
            for task in self._tasks:
                if task.get("person_id") == duplicate_id:
                    task["person_id"] = primary_id
                    task["updated_at"] = primary["updated_at"]
            for review in self._pending_reviews:
                if review.get("candidate_person_id") == duplicate_id:
                    review["candidate_person_id"] = primary_id
                if review.get("existing_person_id") == duplicate_id:
                    review["existing_person_id"] = primary_id
            self._people.pop(duplicate_id, None)
            self._save_people_locked()
            self._save_tasks_locked()
            self._save_pending_reviews_locked()
            self._rewrite_interactions_locked({duplicate_id: primary_id})
            self._save_graph_snapshot_locked()
            self._record_audit_locked(
                action="merge",
                person_ids=[primary_id, duplicate_id],
                actor=actor,
                details={"primary_person_id": primary_id, "duplicate_person_id": duplicate_id, "reason": reason.strip()},
            )
            return json.loads(json.dumps(primary))

    def suppress_person(self, person_id: str, *, suppressed: bool = True, reason: str = "", actor: str = "jarvis") -> Dict[str, Any]:
        with self._lock:
            person = self._people.get(person_id)
            if not person:
                raise KeyError(person_id)
            person["suppressed"] = bool(suppressed)
            person["updated_at"] = self._now()
            self._save_people_locked()
            self._record_audit_locked(
                action="suppress" if suppressed else "unsuppress",
                person_ids=[person_id],
                actor=actor,
                details={"suppressed": bool(suppressed), "reason": reason.strip()},
            )
            return self._person_summary(person)

    def delete_person(self, person_id: str, *, reason: str = "", actor: str = "jarvis") -> None:
        with self._lock:
            person = self._people.get(person_id)
            if not person:
                raise KeyError(person_id)
            deleted_snapshot = {"canonical_name": person.get("canonical_name") or "Unknown", "reason": reason.strip()}
            self._people.pop(person_id, None)
            self._tasks = [task for task in self._tasks if task.get("person_id") != person_id]
            for review in self._pending_reviews:
                if person_id in {review.get("candidate_person_id"), review.get("existing_person_id")} and review.get("status") == "pending":
                    review["status"] = "invalidated"
                    review["updated_at"] = self._now()
            self._save_people_locked()
            self._save_tasks_locked()
            self._save_pending_reviews_locked()
            self._rewrite_interactions_locked({person_id: None})
            self._save_graph_snapshot_locked()
            self._record_audit_locked(action="delete", person_ids=[person_id], actor=actor, details=deleted_snapshot)

    def get_graph_snapshot(self) -> Dict[str, Any]:
        if not self._graph_snapshot_path.exists():
            return {"updated_at": "", "nodes": [], "edges": []}
        try:
            return json.loads(self._graph_snapshot_path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Failed to read graph snapshot: %s", exc)
            return {"updated_at": "", "nodes": [], "edges": []}

    def _get_review(self, review_id: str) -> Dict[str, Any]:
        with self._lock:
            review = next((item for item in self._pending_reviews if item.get("review_id") == review_id), None)
            if not review:
                raise KeyError(review_id)
            return json.loads(json.dumps(review))

    def _load(self) -> None:
        self._ensure_metadata_locked()
        if self._people_path.exists():
            try:
                self._people = json.loads(self._people_path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("Failed to load people store: %s", exc)
                self._people = {}
                self._integrity_warnings.append("people_store_unreadable")
        if self._tasks_path.exists():
            try:
                self._tasks = json.loads(self._tasks_path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("Failed to load social tasks: %s", exc)
                self._tasks = []
                self._integrity_warnings.append("tasks_store_unreadable")
        if self._pending_reviews_path.exists():
            try:
                self._pending_reviews = json.loads(self._pending_reviews_path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("Failed to load review queue: %s", exc)
                self._pending_reviews = []
                self._integrity_warnings.append("review_queue_unreadable")
        if self._interactions_path.exists():
            try:
                with self._interactions_path.open("r", encoding="utf-8") as handle:
                    for raw_line in handle:
                        raw_line = raw_line.strip()
                        if not raw_line:
                            continue
                        payload = json.loads(raw_line)
                        key = str(payload.get("idempotency_key") or "").strip()
                        if key:
                            self._seen_interaction_keys.add(key)
            except Exception as exc:
                logger.warning("Failed to load interactions store: %s", exc)
                self._integrity_warnings.append("interactions_store_unreadable")

    def _save_people_locked(self) -> None:
        self._people_path.write_text(json.dumps(self._people, indent=2, ensure_ascii=False), encoding="utf-8")

    def _save_tasks_locked(self) -> None:
        self._tasks_path.write_text(json.dumps(self._tasks, indent=2, ensure_ascii=False), encoding="utf-8")

    def _save_pending_reviews_locked(self) -> None:
        self._pending_reviews_path.write_text(json.dumps(self._pending_reviews, indent=2, ensure_ascii=False), encoding="utf-8")

    def _save_metadata_locked(self) -> None:
        self._metadata_path.write_text(json.dumps(self._metadata, indent=2, ensure_ascii=False), encoding="utf-8")

    def _save_graph_snapshot_locked(self) -> None:
        nodes = [{"id": "USER", "label": "Kartavya", "kind": "owner", "weight": 1}]
        edges = []
        for person in self._people.values():
            if person.get("suppressed"):
                continue
            nodes.append(
                {
                    "id": person["person_id"],
                    "label": person.get("canonical_name") or "Unknown",
                    "kind": person.get("relationship_to_user") or "unknown",
                    "weight": max(1, int(person.get("interaction_count", 0))),
                }
            )
            edges.append(
                {
                    "source": "USER",
                    "target": person["person_id"],
                    "relation": person.get("relationship_to_user") or "knows",
                    "weight": max(1, int(person.get("interaction_count", 0))),
                }
            )
        payload = {"updated_at": self._now(), "nodes": nodes, "edges": edges}
        self._graph_snapshot_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        self._metadata["updated_at"] = payload["updated_at"]
        self._save_metadata_locked()

    def _append_interaction_locked(self, interaction: Dict[str, Any], person_ids: List[str]) -> None:
        payload = {
            "interaction_id": f"si_{uuid.uuid4().hex[:12]}",
            "owner_id": interaction.get("owner_id") or self.DEFAULT_OWNER_ID,
            "source": interaction.get("source") or "unknown",
            "timestamp": interaction.get("timestamp") or self._now(),
            "session_id": interaction.get("session_id") or "",
            "transcript_or_summary": interaction.get("transcript_or_summary") or "",
            "tone_or_emotion": interaction.get("tone_or_emotion") or "",
            "promises_or_followups": interaction.get("promises_or_followups") or [],
            "artifacts": interaction.get("artifacts") or {},
            "person_ids": person_ids,
            "consent_state": interaction.get("consent_state") or self.DEFAULT_CONSENT_STATE,
            "retention_class": interaction.get("retention_class") or self.DEFAULT_RETENTION_CLASS,
            "confidence": max(0.0, min(1.0, float(interaction.get("confidence") or 0.7))),
            "idempotency_key": interaction.get("idempotency_key") or self._build_idempotency_key(interaction),
        }
        with self._interactions_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self._seen_interaction_keys.add(str(payload["idempotency_key"]))

    def _sync_tasks_locked(self, person_ids: List[str], promises: List[str], timestamp: str, interaction: Dict[str, Any]) -> None:
        if not promises or not person_ids:
            return
        for person_id in person_ids:
            for promise in promises[:5]:
                title = str(promise or "").strip()
                if not title:
                    continue
                exists = next((task for task in self._tasks if task.get("person_id") == person_id and task.get("title") == title and not task.get("resolved")), None)
                if exists:
                    exists["updated_at"] = timestamp
                    continue
                self._tasks.append(
                    {
                        "task_id": f"task_{uuid.uuid4().hex[:12]}",
                        "owner_id": self.DEFAULT_OWNER_ID,
                        "person_id": person_id,
                        "title": title,
                        "source": interaction.get("source") or "unknown",
                        "created_at": timestamp,
                        "updated_at": timestamp,
                        "resolved": False,
                        "consent_state": interaction.get("consent_state") or self.DEFAULT_CONSENT_STATE,
                        "retention_class": interaction.get("retention_class") or self.DEFAULT_RETENTION_CLASS,
                        "confidence": max(0.0, min(1.0, float(interaction.get("confidence") or 0.7))),
                    }
                )

    def _upsert_participant_locked(self, participant: Dict[str, Any], interaction: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
        name = str(participant.get("name") or participant.get("label") or "").strip()
        email = str(participant.get("email") or "").strip().lower()
        phone = str(participant.get("phone") or "").strip()
        handle = str(participant.get("handle") or "").strip().lower()
        if not any([name, email, phone, handle]):
            return None, []

        exact = self._find_person_by_identifiers_locked(email=email, phone=phone, handle=handle)
        now = self._now()
        review_ids: List[str] = []
        existing = exact
        if existing is None:
            name_candidates = self._find_name_candidates_locked(name=name)
            can_reuse_name_only = (
                len(name_candidates) == 1
                and not any([email, phone, handle])
                and not name_candidates[0].get("emails")
                and not name_candidates[0].get("phones")
                and not name_candidates[0].get("handles")
            )
            if can_reuse_name_only:
                existing = name_candidates[0]
            else:
                existing = self._create_person_locked(participant, interaction, now=now)
                for candidate in name_candidates:
                    review_ids.append(self._queue_review_locked(existing, candidate, interaction))

        if name and name not in existing["aliases"] and name != existing["canonical_name"]:
            existing["aliases"].append(name)
        if email and email not in existing["emails"]:
            existing["emails"].append(email)
        if phone and phone not in existing["phones"]:
            existing["phones"].append(phone)
        if handle and handle not in existing["handles"]:
            existing["handles"].append(handle)

        relationship = str(participant.get("relationship") or "").strip().lower()
        if relationship and existing.get("relationship_to_user") in {"", "unknown"}:
            existing["relationship_to_user"] = relationship
        observed_facts = list(participant.get("observed_facts") or [])
        inferred_traits = list(participant.get("inferred_traits") or [])
        existing["observed_facts"] = self._merge_fact_lists(existing.get("observed_facts", []), observed_facts)
        existing["inferred_traits"] = self._merge_fact_lists(existing.get("inferred_traits", []), inferred_traits)
        preferences = [str(value).strip() for value in participant.get("preferences") or [] if str(value).strip()]
        if preferences:
            existing["preferences"] = sorted(set(existing.get("preferences", []) + preferences))
        existing["interaction_count"] = int(existing.get("interaction_count", 0)) + 1
        existing["last_interaction_at"] = interaction.get("timestamp") or now
        existing["recent_interaction_summary"] = self._compact_summary(interaction.get("transcript_or_summary") or "")
        existing["emotional_tone"] = self._compact_summary(str(interaction.get("tone_or_emotion") or ""), 120)
        existing["consent_state"] = interaction.get("consent_state") or existing.get("consent_state") or self.DEFAULT_CONSENT_STATE
        existing["retention_class"] = interaction.get("retention_class") or existing.get("retention_class") or self.DEFAULT_RETENTION_CLASS
        source_ref = interaction.get("source") or "unknown"
        if source_ref not in existing["source_refs"]:
            existing["source_refs"].append(source_ref)
        existing["updated_at"] = now
        self._project_graph_locked(existing)
        return existing, review_ids

    def _create_person_locked(self, participant: Dict[str, Any], interaction: Dict[str, Any], *, now: str) -> Dict[str, Any]:
        name = str(participant.get("name") or participant.get("label") or "").strip()
        email = str(participant.get("email") or "").strip().lower()
        phone = str(participant.get("phone") or "").strip()
        handle = str(participant.get("handle") or "").strip().lower()
        person_id = f"person_{uuid.uuid4().hex[:12]}"
        existing = {
            "person_id": person_id,
            "owner_id": self.DEFAULT_OWNER_ID,
            "canonical_name": name or email or phone or handle or "Unknown",
            "aliases": [value for value in [name] if value],
            "phones": [phone] if phone else [],
            "emails": [email] if email else [],
            "handles": [handle] if handle else [],
            "relationship_to_user": str(participant.get("relationship") or "unknown"),
            "confidence": float(participant.get("confidence") or 0.65),
            "observed_facts": [],
            "inferred_traits": [],
            "preferences": [],
            "recent_interaction_summary": "",
            "interaction_count": 0,
            "last_interaction_at": "",
            "emotional_tone": "",
            "source_refs": [],
            "created_at": now,
            "updated_at": now,
            "suppressed": False,
            "consent_state": interaction.get("consent_state") or self.DEFAULT_CONSENT_STATE,
            "retention_class": interaction.get("retention_class") or self.DEFAULT_RETENTION_CLASS,
        }
        self._people[person_id] = existing
        self._record_audit_locked(
            action="create_person",
            person_ids=[person_id],
            actor="jarvis",
            details={"source": interaction.get("source") or "unknown", "canonical_name": existing["canonical_name"]},
        )
        return existing

    def _queue_review_locked(self, candidate: Dict[str, Any], existing: Dict[str, Any], interaction: Dict[str, Any]) -> str:
        for review in self._pending_reviews:
            if (
                review.get("status") == "pending"
                and review.get("candidate_person_id") == candidate.get("person_id")
                and review.get("existing_person_id") == existing.get("person_id")
            ):
                return str(review["review_id"])
        review_id = f"review_{uuid.uuid4().hex[:12]}"
        review = {
            "review_id": review_id,
            "owner_id": self.DEFAULT_OWNER_ID,
            "status": "pending",
            "match_reason": "ambiguous_name_collision",
            "candidate_person_id": candidate.get("person_id"),
            "existing_person_id": existing.get("person_id"),
            "display_name": candidate.get("canonical_name") or existing.get("canonical_name") or "Unknown",
            "source": interaction.get("source") or "unknown",
            "session_id": interaction.get("session_id") or "",
            "artifacts": interaction.get("artifacts") or {},
            "created_at": self._now(),
            "updated_at": self._now(),
        }
        self._pending_reviews.append(review)
        self._record_audit_locked(
            action="queue_review",
            person_ids=[candidate.get("person_id"), existing.get("person_id")],
            actor="jarvis",
            details={"review_id": review_id, "source": review["source"], "match_reason": review["match_reason"]},
        )
        return review_id

    def _project_graph_locked(self, person: Dict[str, Any]) -> None:
        if not self._graph_service:
            return
        try:
            self._graph_service.add_triple("USER", "knows", person["canonical_name"], subject_type="Person", object_type="Person")
            relationship = person.get("relationship_to_user") or ""
            if relationship and relationship != "unknown":
                self._graph_service.add_triple(person["canonical_name"], relationship, "USER", subject_type="Person", object_type="Person")
            for fact in person.get("observed_facts", [])[:6]:
                value = str(fact.get("value") or "").strip()
                relation = str(fact.get("kind") or "related to").strip()
                if value:
                    self._graph_service.add_triple(person["canonical_name"], relation, value, subject_type="Person", object_type="Entity")
        except Exception as exc:
            logger.debug("Graph projection update failed: %s", exc)

    def _rewrite_interactions_locked(self, remap: Dict[str, Optional[str]]) -> None:
        if not self._interactions_path.exists():
            return
        rewritten: List[str] = []
        with self._interactions_path.open("r", encoding="utf-8") as handle:
            for raw_line in handle:
                raw_line = raw_line.strip()
                if not raw_line:
                    continue
                payload = json.loads(raw_line)
                person_ids = []
                for person_id in payload.get("person_ids") or []:
                    target = remap.get(person_id, person_id)
                    if target and target not in person_ids:
                        person_ids.append(target)
                payload["person_ids"] = person_ids
                rewritten.append(json.dumps(payload, ensure_ascii=False))
        self._interactions_path.write_text("\n".join(rewritten) + ("\n" if rewritten else ""), encoding="utf-8")

    def _find_person_by_identifiers_locked(self, *, email: str, phone: str, handle: str) -> Optional[Dict[str, Any]]:
        for person in self._people.values():
            if email and email in person.get("emails", []):
                return person
            if phone and phone in person.get("phones", []):
                return person
            if handle and handle in person.get("handles", []):
                return person
        return None

    def _find_name_candidates_locked(self, *, name: str) -> List[Dict[str, Any]]:
        lowered_name = str(name or "").strip().lower()
        if not lowered_name:
            return []
        matches: List[Dict[str, Any]] = []
        for person in self._people.values():
            if lowered_name == str(person.get("canonical_name") or "").lower():
                matches.append(person)
                continue
            if any(lowered_name == str(alias).lower() for alias in person.get("aliases", [])):
                matches.append(person)
        return matches

    def _has_pending_review_locked(self, person_id: str) -> bool:
        return any(
            review.get("status") == "pending"
            and person_id in {review.get("candidate_person_id"), review.get("existing_person_id")}
            for review in self._pending_reviews
        )

    @staticmethod
    def _is_identifier_verified_locked(person: Dict[str, Any]) -> bool:
        return bool(person.get("emails") or person.get("phones") or person.get("handles"))

    def _ensure_metadata_locked(self) -> None:
        if self._metadata_path.exists():
            try:
                self._metadata = json.loads(self._metadata_path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("Failed to load social metadata: %s", exc)
                self._metadata = {}
                self._integrity_warnings.append("metadata_unreadable")
        if not self._metadata:
            now = self._now()
            self._metadata = {
                "schema_version": self.SCHEMA_VERSION,
                "created_at": now,
                "updated_at": now,
            }
            self._save_metadata_locked()

    @staticmethod
    def _build_idempotency_key(interaction: Dict[str, Any]) -> str:
        raw = json.dumps(
            {
                "source": interaction.get("source") or "unknown",
                "session_id": interaction.get("session_id") or "",
                "summary": interaction.get("transcript_or_summary") or "",
                "artifacts": interaction.get("artifacts") or {},
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return "idem_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]

    def _record_audit_locked(self, *, action: str, person_ids: List[str], actor: str, details: Dict[str, Any]) -> None:
        payload = {
            "audit_id": f"audit_{uuid.uuid4().hex[:12]}",
            "owner_id": self.DEFAULT_OWNER_ID,
            "timestamp": self._now(),
            "action": action,
            "actor": actor,
            "person_ids": [person_id for person_id in person_ids if person_id],
            "details": details,
        }
        with self._audit_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")

    @staticmethod
    def _merge_fact_lists(left: List[Dict[str, Any]], right: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        merged: Dict[str, Dict[str, Any]] = {}
        for payload in list(left) + list(right):
            if not isinstance(payload, dict):
                continue
            key = (str(payload.get("kind") or "").strip().lower(), str(payload.get("value") or "").strip().lower())
            if not any(key):
                continue
            candidate = {
                "kind": str(payload.get("kind") or "fact").strip(),
                "value": str(payload.get("value") or "").strip(),
                "confidence": max(0.0, min(1.0, float(payload.get("confidence") or 0.5))),
                "source": str(payload.get("source") or "unknown"),
            }
            current = merged.get("|".join(key))
            if current is None or candidate["confidence"] >= current["confidence"]:
                merged["|".join(key)] = candidate
        values = list(merged.values())
        values.sort(key=lambda item: (item["confidence"], item["kind"], item["value"]), reverse=True)
        return values[:20]

    @staticmethod
    def _compact_summary(text: str, limit: int = 200) -> str:
        cleaned = " ".join(str(text or "").split())
        if len(cleaned) <= limit:
            return cleaned
        return cleaned[: limit - 3].rstrip() + "..."

    @staticmethod
    def _matches_query(person: Dict[str, Any], query: str) -> bool:
        haystacks = [
            person.get("canonical_name") or "",
            " ".join(person.get("aliases", [])),
            " ".join(person.get("emails", [])),
            " ".join(person.get("phones", [])),
            " ".join(person.get("handles", [])),
            person.get("recent_interaction_summary") or "",
            person.get("relationship_to_user") or "",
            person.get("consent_state") or "",
        ]
        return query in " ".join(haystacks).lower()

    def _person_summary(self, person: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "person_id": person["person_id"],
            "canonical_name": person.get("canonical_name") or "Unknown",
            "relationship_to_user": person.get("relationship_to_user") or "unknown",
            "interaction_count": int(person.get("interaction_count", 0)),
            "last_interaction_at": person.get("last_interaction_at") or "",
            "recent_interaction_summary": person.get("recent_interaction_summary") or "",
            "suppressed": bool(person.get("suppressed", False)),
            "emails": list(person.get("emails", [])),
            "phones": list(person.get("phones", [])),
            "handles": list(person.get("handles", [])),
            "consent_state": person.get("consent_state") or PersonIntelligenceService.DEFAULT_CONSENT_STATE,
            "review_required": self._has_pending_review_locked(person["person_id"]),
            "identifier_verified": self._is_identifier_verified_locked(person),
        }

    @staticmethod
    def _now() -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
