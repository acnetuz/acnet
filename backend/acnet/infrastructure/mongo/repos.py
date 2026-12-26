"""MongoDB repositories (pymongo async). Documents keep the domain id as `_id`."""

from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from bson.codec_options import CodecOptions
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError, OperationFailure

from acnet.application.repositories import LIST_LIMIT
from acnet.domain.admin import AdminGrant, AdminRecipient
from acnet.domain.custom_domain import CustomDomain, CustomDomainStatus, DomainScope
from acnet.domain.errors import DuplicateRecord
from acnet.domain.forwarding import SEND_WINDOW, Forwarding, ForwardingSend, ForwardingStatus
from acnet.domain.institution import Institution, InstitutionStatus
from acnet.domain.mailbox import Mailbox, MailboxKind, MailboxStatus
from acnet.domain.names import Name, local_key
from acnet.domain.outbound import OutboundFile, OutboundRequest, OutboundStatus
from acnet.domain.transfer import AdminDecision, OwnerDecision, Transfer, TransferStatus
from acnet.domain.user import User

log = logging.getLogger(__name__)

# Dates come back timezone-aware, like the ones the use cases compare them with.
_CODEC = CodecOptions(tz_aware=True)
_NEWEST_FIRST = [("created_at", -1), ("_id", 1)]
_DUPLICATE_KEY = 11000


def _contains(text: str) -> dict[str, str]:
    """Case-insensitive substring match; user input is always escaped."""
    return {"$regex": re.escape(text), "$options": "i"}


def _name_doc(name: Name | None) -> dict[str, str] | None:
    return {"first": name.first, "last": name.last} if name else None


def _name(doc: dict[str, str] | None) -> Name | None:
    return Name(first=doc["first"], last=doc["last"]) if doc else None


def _user_doc(u: User) -> dict[str, Any]:
    return {
        "_id": u.id,
        "telegram_id": u.telegram_id,
        "created_at": u.created_at,
        "locale": u.locale,
        "verified": u.verified,
        "provider": u.provider,
        "external_user_id": u.external_user_id,
        "original_name": _name_doc(u.original_name),
        "display_name": _name_doc(u.display_name),
        "institution_id": u.institution_id,
    }


def _user(d: dict[str, Any]) -> User:
    return User(
        id=d["_id"],
        telegram_id=d["telegram_id"],
        created_at=d["created_at"],
        locale=d["locale"],
        verified=d["verified"],
        provider=d["provider"],
        external_user_id=d["external_user_id"],
        original_name=_name(d["original_name"]),
        display_name=_name(d["display_name"]),
        institution_id=d["institution_id"],
    )


def _inst_doc(i: Institution) -> dict[str, Any]:
    return {
        "_id": i.id,
        "provider": i.provider,
        "external_id": i.external_id,
        "name": i.name,
        "created_at": i.created_at,
        "status": i.status.value,
        "domain": i.domain,
    }


def _inst(d: dict[str, Any]) -> Institution:
    return Institution(
        id=d["_id"],
        provider=d["provider"],
        external_id=d["external_id"],
        name=d["name"],
        created_at=d["created_at"],
        status=InstitutionStatus(d["status"]),
        domain=d["domain"],
    )


def _mailbox_doc(m: Mailbox) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "_id": m.id,
        "owner_id": m.owner_id,
        "institution_id": m.institution_id,
        "local_part": m.local_part,
        "local_key": m.local_key,
        "kind": m.kind.value,
        "status": m.status.value,
        "created_at": m.created_at,
        "domain": m.domain,
        # Unique-index helpers: `address` exists only once the mailbox has a domain (global uniqueness);
        # `open` is set while the local part is held (per-institution uniqueness). Partial filters cannot
        # express `$ne`, hence the explicit flag.
        "open": m.is_open,
    }
    if m.domain:
        doc["address"] = f"{m.local_part}@{m.domain}"
    return doc


def _mailbox(d: dict[str, Any]) -> Mailbox:
    return Mailbox(
        id=d["_id"],
        owner_id=d["owner_id"],
        institution_id=d["institution_id"],
        local_part=d["local_part"],
        kind=MailboxKind(d["kind"]),
        status=MailboxStatus(d["status"]),
        created_at=d["created_at"],
        domain=d["domain"],
    )


def _transfer_doc(t: Transfer) -> dict[str, Any]:
    return {
        "_id": t.id,
        "mailbox_id": t.mailbox_id,
        "address": t.address,
        "from_user_id": t.from_user_id,
        "to_user_id": t.to_user_id,
        "created_at": t.created_at,
        "message": t.message,
        "owner_decision": t.owner_decision.value,
        "admin_decision": t.admin_decision.value,
        "status": t.status.value,
    }


def _transfer(d: dict[str, Any]) -> Transfer:
    return Transfer(
        id=d["_id"],
        mailbox_id=d["mailbox_id"],
        address=d["address"],
        from_user_id=d["from_user_id"],
        to_user_id=d["to_user_id"],
        created_at=d["created_at"],
        message=d["message"],
        owner_decision=OwnerDecision(d["owner_decision"]),
        admin_decision=AdminDecision(d["admin_decision"]),
        status=TransferStatus(d["status"]),
    )


def _outbound_doc(o: OutboundRequest) -> dict[str, Any]:
    return {
        "_id": o.id,
        "owner_id": o.owner_id,
        "mailbox_id": o.mailbox_id,
        "mailbox_address": o.mailbox_address,
        "to": o.to,
        "subject": o.subject,
        "body": o.body,
        "created_at": o.created_at,
        "status": o.status.value,
        "sender_name": o.sender_name,
        # Only Telegram file_ids are stored; attachment bytes never touch the database.
        "files": [{"name": f.name, "size": f.size, "file_id": f.file_id} for f in o.files],
    }


def _outbound(d: dict[str, Any]) -> OutboundRequest:
    return OutboundRequest(
        id=d["_id"],
        owner_id=d["owner_id"],
        mailbox_id=d["mailbox_id"],
        mailbox_address=d["mailbox_address"],
        to=d["to"],
        subject=d["subject"],
        body=d["body"],
        created_at=d["created_at"],
        status=OutboundStatus(d["status"]),
        sender_name=d.get("sender_name"),
        files=tuple(OutboundFile(name=f["name"], size=f["size"], file_id=f["file_id"]) for f in d["files"]),
    )


def _domain_doc(c: CustomDomain) -> dict[str, Any]:
    return {
        "_id": c.id,
        "owner_id": c.owner_id,
        "domain": c.domain,
        "scope": c.scope.value,
        "token": c.token,
        "created_at": c.created_at,
        "status": c.status.value,
        "institution_id": c.institution_id,
        "open": c.status is not CustomDomainStatus.REJECTED,
    }


def _domain(d: dict[str, Any]) -> CustomDomain:
    return CustomDomain(
        id=d["_id"],
        owner_id=d["owner_id"],
        domain=d["domain"],
        scope=DomainScope(d["scope"]),
        token=d["token"],
        created_at=d["created_at"],
        status=CustomDomainStatus(d["status"]),
        institution_id=d["institution_id"],
    )


@dataclass(frozen=True, slots=True)
class MongoStore:
    """Collections: users, institutions, mailboxes, transfers, outbound, custom_domains, forwarding,
    forwarding_sends, admin_recipients, admin_tokens, admin_sessions."""

    db: AsyncDatabase

    def _col(self, name: str) -> Any:
        return self.db.get_collection(name, codec_options=_CODEC)

    @property
    def users(self) -> MongoUsers:
        return MongoUsers(self._col("users"))

    @property
    def institutions(self) -> MongoInstitutions:
        return MongoInstitutions(self._col("institutions"))

    @property
    def mailboxes(self) -> MongoMailboxes:
        return MongoMailboxes(self._col("mailboxes"))

    @property
    def transfers(self) -> MongoTransfers:
        return MongoTransfers(self._col("transfers"))

    @property
    def outbound(self) -> MongoOutbound:
        return MongoOutbound(self._col("outbound"))

    @property
    def custom_domains(self) -> MongoCustomDomains:
        return MongoCustomDomains(self._col("custom_domains"))

    @property
    def forwarding(self) -> MongoForwarding:
        return MongoForwarding(self._col("forwarding"), self._col("forwarding_sends"))

    @property
    def admin_recipients(self) -> MongoAdminRecipients:
        return MongoAdminRecipients(self._col("admin_recipients"))

    @property
    def admin_tokens(self) -> MongoAdminGrants:
        return MongoAdminGrants(self._col("admin_tokens"))

    @property
    def admin_sessions(self) -> MongoAdminGrants:
        return MongoAdminGrants(self._col("admin_sessions"))

    async def ensure_indexes(self) -> None:
        """Backfills `local_key` and creates indexes.

        Non-unique predecessors with the same key pattern are dropped first, because Mongo refuses to
        recreate an index with the same keys and different options. Unique indexes added after launch
        may meet older duplicates: those are logged for an operator and startup continues.
        """
        users = self.db["users"]
        await users.create_index("telegram_id", unique=True)
        await users.create_index("institution_id")

        institutions = self.db["institutions"]
        await institutions.create_index([("provider", 1), ("external_id", 1)], unique=True)
        await institutions.create_index([("status", 1), ("created_at", -1)])
        await _drop_index(institutions, "domain_1")
        await _tolerant_unique_index(
            institutions,
            "domain",
            name="institutions_domain_unique",
            partialFilterExpression={"domain": {"$type": "string"}},
        )

        mailboxes = self.db["mailboxes"]
        await mailboxes.update_many(
            {"local_key": {"$exists": False}},
            [{"$set": {"local_key": {"$replaceAll": {"input": "$local_part", "find": ".", "replacement": ""}}}}],
        )
        await _drop_index(mailboxes, "institution_id_1_local_part_1")
        # Kept next to the stricter local_key index: it still holds where that one cannot be built.
        await mailboxes.create_index(
            [("institution_id", 1), ("local_part", 1)],
            name="mailboxes_open_local_part_unique",
            unique=True,
            partialFilterExpression={"open": True},
        )
        await _tolerant_unique_index(
            mailboxes,
            [("institution_id", 1), ("local_key", 1)],
            name="mailboxes_open_local_key_unique",
            partialFilterExpression={"open": True},
        )
        await mailboxes.create_index("address", name="mailboxes_address_unique", unique=True, sparse=True)
        await _drop_index(mailboxes, "local_part_1_domain_1")
        await mailboxes.create_index([("local_key", 1), ("domain", 1)])
        await mailboxes.create_index("owner_id")
        await mailboxes.create_index([("status", 1), ("created_at", -1)])

        transfers = self.db["transfers"]
        await transfers.create_index("from_user_id")
        await transfers.create_index("to_user_id")
        await transfers.create_index([("mailbox_id", 1), ("status", 1)])
        await _tolerant_unique_index(
            transfers,
            [("mailbox_id", 1), ("to_user_id", 1)],
            name="transfers_open_requester_unique",
            partialFilterExpression={"status": TransferStatus.PENDING.value},
        )
        await transfers.create_index([("status", 1), ("created_at", -1)])

        outbound = self.db["outbound"]
        await outbound.create_index("owner_id")
        await outbound.create_index([("mailbox_id", 1), ("status", 1)])
        await outbound.create_index([("status", 1), ("created_at", -1)])

        domains = self.db["custom_domains"]
        await _drop_index(domains, "domain_1")
        await domains.create_index(
            "domain",
            name="custom_domains_open_domain_unique",
            unique=True,
            partialFilterExpression={"open": True},
        )
        await domains.create_index("owner_id")
        await domains.create_index([("status", 1), ("created_at", -1)])

        sends = self.db["forwarding_sends"]
        await sends.create_index("user_id")
        await sends.create_index("target")
        await sends.create_index("at", expireAfterSeconds=int(SEND_WINDOW.total_seconds()))
        for name in ("admin_tokens", "admin_sessions"):
            await self.db[name].create_index("expires_at", expireAfterSeconds=0)


async def _drop_index(col: Any, name: str) -> None:
    try:
        await col.drop_index(name)
    except OperationFailure:
        # Missing index or collection: nothing to replace.
        pass


async def _tolerant_unique_index(col: Any, keys: Any, *, name: str, **options: Any) -> None:
    try:
        await col.create_index(keys, name=name, unique=True, **options)
    except OperationFailure as exc:
        if exc.code != _DUPLICATE_KEY:
            raise
        log.error("unique index %s not created: %s holds duplicates, resolve them and restart", name, col.name)


async def _write(operation: Awaitable[Any]) -> Any:
    try:
        return await operation
    except DuplicateKeyError as exc:
        # The driver message quotes the stored value, so it stays out of the error shown to users.
        raise DuplicateRecord("already exists") from exc


class _Repo:
    def __init__(self, col: Any) -> None:
        self._col = col

    async def _find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        return await self._col.find_one(query)

    async def _put(self, doc: dict[str, Any]) -> None:
        await _write(self._col.replace_one({"_id": doc["_id"]}, doc, upsert=True))

    async def _replace_if(self, doc: dict[str, Any], expected: dict[str, Any]) -> bool:
        result = await _write(self._col.replace_one({"_id": doc["_id"], **expected}, doc))
        return result.matched_count == 1

    async def _recent(self, status: Any, limit: int) -> list[dict[str, Any]]:
        query = {} if status is None else {"status": status.value}
        return await self._col.find(query).sort(_NEWEST_FIRST).limit(limit).to_list()

    async def _page(self, query: dict[str, Any], limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        docs = await self._col.find(query).sort(_NEWEST_FIRST).skip(offset).limit(limit).to_list()
        return docs, await self._col.count_documents(query)

    async def _count(self, status: Any) -> int:
        return await self._col.count_documents({"status": status.value})


class MongoUsers(_Repo):
    async def get_by_id(self, user_id: str) -> User | None:
        doc = await self._find_one({"_id": user_id})
        return _user(doc) if doc else None

    async def get_many(self, user_ids: Collection[str]) -> Mapping[str, User]:
        return {d["_id"]: _user(d) async for d in self._col.find({"_id": {"$in": list(user_ids)}})}

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        doc = await self._find_one({"telegram_id": telegram_id})
        return _user(doc) if doc else None

    async def list_by_telegram_ids(self, telegram_ids: Collection[int]) -> Sequence[User]:
        return [_user(d) async for d in self._col.find({"telegram_id": {"$in": list(telegram_ids)}})]

    async def list_by_institution(self, institution_id: str) -> Sequence[User]:
        return [_user(d) async for d in self._col.find({"institution_id": institution_id})]

    async def count_by_institution(self, institution_ids: Collection[str]) -> Mapping[str, int]:
        cursor = await self._col.aggregate(
            [
                {"$match": {"institution_id": {"$in": list(institution_ids)}}},
                {"$group": {"_id": "$institution_id", "n": {"$sum": 1}}},
            ]
        )
        return {d["_id"]: d["n"] async for d in cursor}

    async def count(self) -> int:
        return await self._col.estimated_document_count()

    async def search(
        self, q: str, *, also_ids: Collection[str] = (), limit: int, offset: int = 0
    ) -> tuple[Sequence[User], int]:
        words = q.split()
        query: dict[str, Any] = {}
        if words:
            names = ("display_name.first", "display_name.last", "original_name.first", "original_name.last")
            either: list[dict[str, Any]] = [
                {"$and": [{"$or": [{field: _contains(word)} for field in names]} for word in words]},
                {"_id": {"$in": list(also_ids)}},
            ]
            digits = q.strip()
            if digits.isascii() and digits.isdigit() and len(digits) <= 18:  # fits a Mongo int64
                either.append({"telegram_id": int(digits)})
            query = {"$or": either}
        docs, total = await self._page(query, limit, offset)
        return [_user(d) for d in docs], total

    async def save(self, user: User) -> None:
        await self._put(_user_doc(user))


class MongoInstitutions(_Repo):
    async def get(self, institution_id: str) -> Institution | None:
        doc = await self._find_one({"_id": institution_id})
        return _inst(doc) if doc else None

    async def get_many(self, institution_ids: Collection[str]) -> Mapping[str, Institution]:
        return {d["_id"]: _inst(d) async for d in self._col.find({"_id": {"$in": list(institution_ids)}})}

    async def find_by_external(self, provider: str, external_id: str) -> Institution | None:
        doc = await self._find_one({"provider": provider, "external_id": external_id})
        return _inst(doc) if doc else None

    async def find_by_domain(self, domain: str) -> Institution | None:
        doc = await self._find_one({"domain": domain})
        return _inst(doc) if doc else None

    async def save(self, institution: Institution) -> None:
        await self._put(_inst_doc(institution))

    async def replace_if(self, institution: Institution, *, status: InstitutionStatus) -> bool:
        return await self._replace_if(_inst_doc(institution), {"status": status.value})

    async def list_pending(self) -> Sequence[Institution]:
        return [_inst(d) async for d in self._col.find({"status": InstitutionStatus.PENDING.value})]

    async def list_recent(self, status: InstitutionStatus | None, limit: int = LIST_LIMIT) -> Sequence[Institution]:
        return [_inst(d) for d in await self._recent(status, limit)]

    async def count(self, status: InstitutionStatus) -> int:
        return await self._count(status)


class MongoMailboxes(_Repo):
    async def get(self, mailbox_id: str) -> Mailbox | None:
        doc = await self._find_one({"_id": mailbox_id})
        return _mailbox(doc) if doc else None

    async def _by_key(self, local_part: str, scope: dict[str, str]) -> Mailbox | None:
        query = {**scope, "local_key": local_key(local_part), "status": {"$ne": MailboxStatus.DENIED.value}}
        # Mailboxes older than the unique index may share a key: the exact address wins, then the oldest.
        found = [_mailbox(d) async for d in self._col.find(query)]
        untagged = local_part.split("+", 1)[0].lower()
        return min(found, key=lambda m: (m.local_part != untagged, m.created_at), default=None)

    async def find_open(self, institution_id: str, local_part: str) -> Mailbox | None:
        return await self._by_key(local_part, {"institution_id": institution_id})

    async def find_by_address(self, local_part: str, domain: str) -> Mailbox | None:
        return await self._by_key(local_part, {"domain": domain})

    async def list_by_owner(self, owner_id: str) -> Sequence[Mailbox]:
        return [_mailbox(d) async for d in self._col.find({"owner_id": owner_id})]

    async def list_by_owners(self, owner_ids: Collection[str]) -> Sequence[Mailbox]:
        return [_mailbox(d) async for d in self._col.find({"owner_id": {"$in": list(owner_ids)}})]

    async def list_by_institution(self, institution_id: str, status: MailboxStatus) -> Sequence[Mailbox]:
        return [
            _mailbox(d) async for d in self._col.find({"institution_id": institution_id, "status": status.value})
        ]

    async def list_pending(self) -> Sequence[Mailbox]:
        return [_mailbox(d) async for d in self._col.find({"status": MailboxStatus.PENDING_ADMIN.value})]

    async def count_custom_by_owner(self, owner_id: str) -> int:
        return await self._col.count_documents(
            {"owner_id": owner_id, "kind": MailboxKind.CUSTOM.value, "status": {"$ne": "denied"}}
        )

    async def owns_active(self, owner_id: str) -> bool:
        return await self._find_one({"owner_id": owner_id, "status": MailboxStatus.ACTIVE.value}) is not None

    async def count(self, status: MailboxStatus) -> int:
        return await self._count(status)

    async def search(
        self,
        q: str,
        *,
        status: MailboxStatus | None = None,
        owner_ids: Collection[str] = (),
        limit: int,
        offset: int = 0,
    ) -> tuple[Sequence[Mailbox], int]:
        query: dict[str, Any] = {} if status is None else {"status": status.value}
        if needle := q.strip():
            query["$or"] = [
                {"address": _contains(needle)},
                {"local_part": _contains(needle)},
                {"owner_id": {"$in": list(owner_ids)}},
            ]
        docs, total = await self._page(query, limit, offset)
        return [_mailbox(d) for d in docs], total

    async def owners_matching(self, q: str, limit: int = LIST_LIMIT) -> Collection[str]:
        match = _contains(q.strip())
        query = {"open": True, "$or": [{"address": match}, {"local_part": match}]}
        return {d["owner_id"] async for d in self._col.find(query, {"owner_id": 1}).limit(limit)}

    async def save(self, mailbox: Mailbox) -> None:
        await self._put(_mailbox_doc(mailbox))

    async def replace_if(self, mailbox: Mailbox, *, status: MailboxStatus) -> bool:
        return await self._replace_if(_mailbox_doc(mailbox), {"status": status.value, "owner_id": mailbox.owner_id})

    async def change_owner(self, mailbox_id: str, *, from_owner: str, to_owner: str) -> bool:
        result = await self._col.update_one(
            {"_id": mailbox_id, "owner_id": from_owner, "open": True}, {"$set": {"owner_id": to_owner}}
        )
        return result.matched_count == 1

    async def delete(self, mailbox_id: str) -> None:
        await self._col.delete_one({"_id": mailbox_id})


class MongoTransfers(_Repo):
    async def get(self, transfer_id: str) -> Transfer | None:
        doc = await self._find_one({"_id": transfer_id})
        return _transfer(doc) if doc else None

    async def list_for_user(self, user_id: str) -> Sequence[Transfer]:
        query = {"$or": [{"from_user_id": user_id}, {"to_user_id": user_id}]}
        return [_transfer(d) async for d in self._col.find(query)]

    async def list_open_by_mailbox(self, mailbox_id: str) -> Sequence[Transfer]:
        query = {"mailbox_id": mailbox_id, "status": TransferStatus.PENDING.value}
        return [_transfer(d) async for d in self._col.find(query)]

    async def save(self, transfer: Transfer) -> None:
        await self._put(_transfer_doc(transfer))

    async def replace_if(self, transfer: Transfer, *, previous: Transfer) -> bool:
        expected = {
            "status": previous.status.value,
            "owner_decision": previous.owner_decision.value,
            "admin_decision": previous.admin_decision.value,
        }
        return await self._replace_if(_transfer_doc(transfer), expected)

    async def list_pending(self) -> Sequence[Transfer]:
        return [_transfer(d) async for d in self._col.find({"status": TransferStatus.PENDING.value})]

    async def list_recent(self, status: TransferStatus | None, limit: int = LIST_LIMIT) -> Sequence[Transfer]:
        return [_transfer(d) for d in await self._recent(status, limit)]

    async def count(self, status: TransferStatus) -> int:
        return await self._count(status)


class MongoOutbound(_Repo):
    async def get(self, outbound_id: str) -> OutboundRequest | None:
        doc = await self._find_one({"_id": outbound_id})
        return _outbound(doc) if doc else None

    async def list_by_owner(self, owner_id: str) -> Sequence[OutboundRequest]:
        return [_outbound(d) async for d in self._col.find({"owner_id": owner_id})]

    async def list_pending_by_mailbox(self, mailbox_id: str) -> Sequence[OutboundRequest]:
        query = {"mailbox_id": mailbox_id, "status": OutboundStatus.PENDING.value}
        return [_outbound(d) async for d in self._col.find(query)]

    async def save(self, outbound: OutboundRequest) -> None:
        await self._put(_outbound_doc(outbound))

    async def replace_if(self, outbound: OutboundRequest, *, status: OutboundStatus) -> bool:
        return await self._replace_if(_outbound_doc(outbound), {"status": status.value})

    async def list_pending(self) -> Sequence[OutboundRequest]:
        return [_outbound(d) async for d in self._col.find({"status": OutboundStatus.PENDING.value})]

    async def list_recent(self, status: OutboundStatus | None, limit: int = LIST_LIMIT) -> Sequence[OutboundRequest]:
        return [_outbound(d) for d in await self._recent(status, limit)]

    async def count(self, status: OutboundStatus) -> int:
        return await self._count(status)


class MongoCustomDomains(_Repo):
    async def get(self, domain_id: str) -> CustomDomain | None:
        doc = await self._find_one({"_id": domain_id})
        return _domain(doc) if doc else None

    async def find_open_by_domain(self, domain: str) -> CustomDomain | None:
        doc = await self._find_one({"domain": domain, "open": True})
        return _domain(doc) if doc else None

    async def list_by_owner(self, owner_id: str) -> Sequence[CustomDomain]:
        return [_domain(d) async for d in self._col.find({"owner_id": owner_id})]

    async def save(self, domain: CustomDomain) -> None:
        await self._put(_domain_doc(domain))

    async def replace_if(self, domain: CustomDomain, *, status: CustomDomainStatus) -> bool:
        return await self._replace_if(_domain_doc(domain), {"status": status.value})

    async def list_pending(self) -> Sequence[CustomDomain]:
        return [_domain(d) async for d in self._col.find({"status": CustomDomainStatus.PENDING_ADMIN.value})]

    async def list_recent(self, status: CustomDomainStatus | None, limit: int = LIST_LIMIT) -> Sequence[CustomDomain]:
        return [_domain(d) for d in await self._recent(status, limit)]

    async def count(self, status: CustomDomainStatus) -> int:
        return await self._count(status)


def _forwarding(d: dict[str, Any]) -> Forwarding:
    return Forwarding(
        user_id=d["_id"],
        email=d["email"],
        status=ForwardingStatus(d["status"]),
        code_hash=d["code_hash"],
        expires_at=d["expires_at"],
        attempts=d["attempts"],
    )


class MongoForwarding(_Repo):
    def __init__(self, col: Any, sends: Any) -> None:
        super().__init__(col)
        self._sends = sends

    async def get(self, user_id: str) -> Forwarding | None:
        doc = await self._find_one({"_id": user_id})
        return _forwarding(doc) if doc else None

    async def save(self, forwarding: Forwarding) -> None:
        await self._put(
            {
                "_id": forwarding.user_id,
                "email": forwarding.email,
                "status": forwarding.status.value,
                "code_hash": forwarding.code_hash,
                "expires_at": forwarding.expires_at,
                "attempts": forwarding.attempts,
            }
        )

    async def delete(self, user_id: str) -> None:
        await self._col.delete_one({"_id": user_id})

    async def take_attempt(self, user_id: str, *, max_attempts: int) -> Forwarding | None:
        doc = await self._col.find_one_and_update(
            {"_id": user_id, "status": ForwardingStatus.PENDING.value, "attempts": {"$lt": max_attempts}},
            {"$inc": {"attempts": 1}},
            return_document=ReturnDocument.AFTER,
        )
        return _forwarding(doc) if doc else None

    async def confirm(self, user_id: str, *, code_hash: str) -> Forwarding | None:
        doc = await self._col.find_one_and_update(
            {"_id": user_id, "status": ForwardingStatus.PENDING.value, "code_hash": code_hash},
            {
                "$set": {
                    "status": ForwardingStatus.VERIFIED.value,
                    "code_hash": None,
                    "expires_at": None,
                    "attempts": 0,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        return _forwarding(doc) if doc else None

    async def record_send(self, send: ForwardingSend) -> None:
        await self._sends.insert_one({"_id": send.id, "user_id": send.user_id, "target": send.target, "at": send.at})

    async def sends_since(self, since: datetime, *, user_id: str, target: str) -> Sequence[ForwardingSend]:
        query = {"at": {"$gt": since}, "$or": [{"user_id": user_id}, {"target": target}]}
        return [
            ForwardingSend(id=d["_id"], user_id=d["user_id"], target=d["target"], at=d["at"])
            async for d in self._sends.find(query)
        ]


def _recipient(d: dict[str, Any]) -> AdminRecipient:
    return AdminRecipient(telegram_id=d["_id"], label=d["label"], added_at=d["added_at"])


class MongoAdminRecipients(_Repo):
    async def get(self, telegram_id: int) -> AdminRecipient | None:
        doc = await self._find_one({"_id": telegram_id})
        return _recipient(doc) if doc else None

    async def list_all(self) -> Sequence[AdminRecipient]:
        return [_recipient(d) async for d in self._col.find().sort("added_at", 1)]

    async def save(self, recipient: AdminRecipient) -> None:
        await self._put({"_id": recipient.telegram_id, "label": recipient.label, "added_at": recipient.added_at})

    async def delete(self, telegram_id: int) -> bool:
        return (await self._col.delete_one({"_id": telegram_id})).deleted_count == 1


def _grant(d: dict[str, Any]) -> AdminGrant:
    return AdminGrant(key=d["_id"], telegram_id=d["telegram_id"], expires_at=d["expires_at"])


class MongoAdminGrants(_Repo):
    async def save(self, grant: AdminGrant) -> None:
        await self._put({"_id": grant.key, "telegram_id": grant.telegram_id, "expires_at": grant.expires_at})

    async def get(self, key: str) -> AdminGrant | None:
        doc = await self._find_one({"_id": key})
        return _grant(doc) if doc else None

    async def take(self, key: str) -> AdminGrant | None:
        doc = await self._col.find_one_and_delete({"_id": key})
        return _grant(doc) if doc else None
