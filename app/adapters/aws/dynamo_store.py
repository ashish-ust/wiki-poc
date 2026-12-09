"""Store port on one DynamoDB table (on-demand, PITR on).

Key design (docs/ARCHITECTURE.md mirrors this table):

| PK                 | SK                     | Item                                         |
|--------------------|------------------------|----------------------------------------------|
| ``SPACE#id``       | ``META``               | space (GSI1: ``SPACES`` / key)               |
| ``SPACEKEY#KEY``   | ``META``               | key -> space id (uniqueness)                 |
| ``SPACE#id``       | ``PAGE#id``            | page metadata, as attributes                 |
|                    |                        | (GSI1: ``CHILDREN#space#parent`` / position) |
|                    |                        | (GSI2: ``RECENT#space`` / updatedAt#id)      |
| ``SPACE#id``       | ``MEMBER#user``        | role (GSI1: ``MEMBERSHIPS#user`` / space)    |
| ``SPACE#id``       | ``TEMPLATE#name``      | template                                     |
| ``PAGE#id``        | ``META``               | page -> space id pointer                     |
| ``PAGE#id``        | ``VER#000042``         | version record (S3 version id, author, ...)  |
| ``PAGE#id``        | ``DRAFT#owner``        | draft markdown                               |
| ``PAGE#id``        | ``COMMENT#ts#id``      | comment                                      |
| ``PAGE#id``        | ``ATT#name``           | attachment metadata                          |
| ``PAGE#id``        | ``LOCK``               | editing lock (``ttl``)                       |
| ``PAGE#id``        | ``LABEL#label``        | label marker (GSI1: ``LABEL#label`` / sp#pg) |
| ``PAGE#id``        | ``LINKTO#target``      | forward link (to rewrite backlinks)          |
| ``LINK#target``    | ``FROM#source``        | backlink                                     |
| ``USER#id``        | ``PROFILE``            | user profile (GSI1: ``USERS`` / email)       |
| ``EMAIL#email``    | ``USER``               | email -> user id (uniqueness, lookups)       |
| ``USER#id``        | ``TOKEN#hash``         | PAT (hash only)                              |
| ``TOKENHASH#hash`` | ``TOKEN``              | PAT lookup by hash                           |
| ``COUNTER#key``    | ``COUNTER``            | rate-limit / quota counter (``ttl``)         |

GSI1 is an overloaded "list" index (labels, children in order, spaces, users, memberships);
GSI2 holds recent changes per space. No Scans: every list is a Query.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Iterator, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, TypeVar

from botocore.exceptions import ClientError
from pydantic import BaseModel

from app.core.errors import AlreadyExistsError, ConflictError
from app.core.models import (
    Attachment,
    Comment,
    Draft,
    Lock,
    Member,
    Page,
    PageVersion,
    Role,
    Space,
    Template,
    Token,
    User,
)

M = TypeVar("M", bound=BaseModel)
Item = dict[str, Any]

ROOT = "ROOT"
MAX_TRANSACT = 100


def _ts(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _ver_sk(version: int) -> str:
    return f"VER#{version:06d}"


def _children_pk(space_id: str, parent_id: str | None) -> str:
    return f"CHILDREN#{space_id}#{parent_id or ROOT}"


def _cancel_codes(exc: ClientError) -> list[str]:
    reasons = exc.response.get("CancellationReasons") or []
    return [str(r.get("Code", "")) for r in reasons]


class DynamoStore:
    """``table`` is a boto3 ``Table`` resource (tests pass one bound to moto)."""

    def __init__(self, table: Any) -> None:
        self.table = table
        self.name: str = table.name
        self.client = table.meta.client  # high-level (Python types) client of the resource
        self._page_space: dict[str, str] = {}  # page id -> space id (never changes)

    # ---------------------------------------------------------------- helpers
    def _get(self, pk: str, sk: str) -> Item | None:
        item: Item | None = self.table.get_item(Key={"PK": pk, "SK": sk}, ConsistentRead=True).get(
            "Item"
        )
        return item

    def _query(self, **kwargs: Any) -> Iterator[Item]:
        while True:
            resp = self.table.query(**kwargs)
            yield from resp.get("Items", [])
            last = resp.get("LastEvaluatedKey")
            if not last:
                return
            kwargs["ExclusiveStartKey"] = last

    def _partition(self, pk: str, prefix: str) -> Iterator[Item]:
        if not prefix:
            return self._query(
                KeyConditionExpression="PK = :pk",
                ExpressionAttributeValues={":pk": pk},
                ConsistentRead=True,
            )
        return self._query(
            KeyConditionExpression="PK = :pk AND begins_with(SK, :p)",
            ExpressionAttributeValues={":pk": pk, ":p": prefix},
            ConsistentRead=True,
        )

    def _gsi1(self, pk: str, *, forward: bool = True) -> Iterator[Item]:
        return self._query(
            IndexName="GSI1",
            KeyConditionExpression="GSI1PK = :pk",
            ExpressionAttributeValues={":pk": pk},
            ScanIndexForward=forward,
        )

    def _put_data(self, pk: str, sk: str, model: BaseModel, **extra: Any) -> None:
        self.table.put_item(Item={"PK": pk, "SK": sk, "data": model.model_dump_json(), **extra})

    @staticmethod
    def _load(cls: type[M], item: Item | None) -> M | None:
        return cls.model_validate_json(item["data"]) if item else None

    def _transact(self, items: Sequence[Item]) -> None:
        for start in range(0, len(items), MAX_TRANSACT):
            self.client.transact_write_items(
                TransactItems=list(items[start : start + MAX_TRANSACT])
            )

    def _delete_keys(self, keys: Iterable[tuple[str, str]]) -> None:
        with self.table.batch_writer() as batch:
            for pk, sk in dict.fromkeys(keys):
                batch.delete_item(Key={"PK": pk, "SK": sk})

    # ---------------------------------------------------------------- spaces
    def _space_item(self, space: Space) -> Item:
        return {
            "PK": f"SPACE#{space.id}",
            "SK": "META",
            "GSI1PK": "SPACES",
            "GSI1SK": space.key,
            "data": space.model_dump_json(),
        }

    def create_space(self, space: Space) -> None:
        try:
            self._transact(
                [
                    {
                        "Put": {
                            "TableName": self.name,
                            "Item": self._space_item(space),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self.name,
                            "Item": {
                                "PK": f"SPACEKEY#{space.key}",
                                "SK": "META",
                                "space_id": space.id,
                            },
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                ]
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "TransactionCanceledException":
                raise AlreadyExistsError(f"space {space.key} already exists") from exc
            raise

    def get_space(self, space_id: str) -> Space | None:
        return self._load(Space, self._get(f"SPACE#{space_id}", "META"))

    def get_space_by_key(self, key: str) -> Space | None:
        pointer = self._get(f"SPACEKEY#{key}", "META")
        return self.get_space(pointer["space_id"]) if pointer else None

    def list_spaces(self) -> list[Space]:
        return [Space.model_validate_json(i["data"]) for i in self._gsi1("SPACES")]

    def update_space(self, space: Space) -> None:
        old = self.get_space(space.id)
        items: list[Item] = [{"Put": {"TableName": self.name, "Item": self._space_item(space)}}]
        if old and old.key != space.key:
            items.append(
                {
                    "Put": {
                        "TableName": self.name,
                        "Item": {"PK": f"SPACEKEY#{space.key}", "SK": "META", "space_id": space.id},
                        "ConditionExpression": "attribute_not_exists(PK)",
                    }
                }
            )
            items.append(
                {
                    "Delete": {
                        "TableName": self.name,
                        "Key": {"PK": f"SPACEKEY#{old.key}", "SK": "META"},
                    }
                }
            )
        try:
            self._transact(items)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "TransactionCanceledException":
                raise AlreadyExistsError(f"space {space.key} already exists") from exc
            raise

    # ---------------------------------------------------------------- members
    def put_member(self, member: Member) -> None:
        self.table.put_item(
            Item={
                "PK": f"SPACE#{member.space_id}",
                "SK": f"MEMBER#{member.user_id}",
                "GSI1PK": f"MEMBERSHIPS#{member.user_id}",
                "GSI1SK": member.space_id,
                "space_id": member.space_id,
                "user_id": member.user_id,
                "role": member.role.value,
            }
        )

    @staticmethod
    def _member(item: Item) -> Member:
        return Member(space_id=item["space_id"], user_id=item["user_id"], role=Role(item["role"]))

    def get_member(self, space_id: str, user_id: str) -> Member | None:
        item = self._get(f"SPACE#{space_id}", f"MEMBER#{user_id}")
        return self._member(item) if item else None

    def remove_member(self, space_id: str, user_id: str) -> None:
        self.table.delete_item(Key={"PK": f"SPACE#{space_id}", "SK": f"MEMBER#{user_id}"})

    def list_members(self, space_id: str) -> list[Member]:
        return [self._member(i) for i in self._partition(f"SPACE#{space_id}", "MEMBER#")]

    def list_memberships(self, user_id: str) -> list[Member]:
        return [self._member(i) for i in self._gsi1(f"MEMBERSHIPS#{user_id}")]

    # ---------------------------------------------------------------- users
    def put_user(self, user: User) -> None:
        old = self.get_user(user.id)
        items: list[Item] = [
            {
                "Put": {
                    "TableName": self.name,
                    "Item": {
                        "PK": f"USER#{user.id}",
                        "SK": "PROFILE",
                        "GSI1PK": "USERS",
                        "GSI1SK": user.email,
                        "data": user.model_dump_json(),
                    },
                }
            },
            {
                "Put": {
                    "TableName": self.name,
                    "Item": {"PK": f"EMAIL#{user.email}", "SK": "USER", "user_id": user.id},
                }
            },
        ]
        if old and old.email != user.email:
            items.append(
                {
                    "Delete": {
                        "TableName": self.name,
                        "Key": {"PK": f"EMAIL#{old.email}", "SK": "USER"},
                    }
                }
            )
        self._transact(items)

    def get_user(self, user_id: str) -> User | None:
        return self._load(User, self._get(f"USER#{user_id}", "PROFILE"))

    def get_user_by_email(self, email: str) -> User | None:
        pointer = self._get(f"EMAIL#{email.lower()}", "USER")
        return self.get_user(pointer["user_id"]) if pointer else None

    def list_users(self) -> list[User]:
        return [User.model_validate_json(i["data"]) for i in self._gsi1("USERS")]

    # ---------------------------------------------------------------- pages
    @staticmethod
    def _page_item(page: Page) -> Item:
        return {
            "PK": f"SPACE#{page.space_id}",
            "SK": f"PAGE#{page.id}",
            "GSI1PK": _children_pk(page.space_id, page.parent_id),
            "GSI1SK": f"{page.position}#{page.id}",
            "GSI2PK": f"RECENT#{page.space_id}",
            "GSI2SK": f"{_ts(page.updated_at)}#{page.id}",
            "id": page.id,
            "space_id": page.space_id,
            "parent_id": page.parent_id or "",
            "title": page.title,
            "position": page.position,
            "version": page.version,
            "labels": list(page.labels),
            "created_at": _ts(page.created_at),
            "created_by": page.created_by,
            "updated_at": _ts(page.updated_at),
            "updated_by": page.updated_by,
        }

    @staticmethod
    def _page(item: Item) -> Page:
        return Page(
            id=item["id"],
            space_id=item["space_id"],
            parent_id=item.get("parent_id") or None,
            title=item["title"],
            position=item["position"],
            version=int(item["version"]),
            labels=list(item.get("labels") or []),
            created_at=_dt(item["created_at"]),
            created_by=item["created_by"],
            updated_at=_dt(item["updated_at"]),
            updated_by=item["updated_by"],
        )

    def _version_put(self, version: PageVersion) -> Item:
        return {
            "Put": {
                "TableName": self.name,
                "Item": {
                    "PK": f"PAGE#{version.page_id}",
                    "SK": _ver_sk(version.version),
                    "data": version.model_dump_json(),
                },
                "ConditionExpression": "attribute_not_exists(PK)",
            }
        }

    def _label_item(self, page: Page, label: str) -> Item:
        return {
            "PK": f"PAGE#{page.id}",
            "SK": f"LABEL#{label}",
            "GSI1PK": f"LABEL#{label}",
            "GSI1SK": f"{page.space_id}#{page.id}",
            "space_id": page.space_id,
            "page_id": page.id,
        }

    def create_page(self, page: Page, version: PageVersion) -> None:
        items: list[Item] = [
            {
                "Put": {
                    "TableName": self.name,
                    "Item": self._page_item(page),
                    "ConditionExpression": "attribute_not_exists(PK)",
                }
            },
            {
                "Put": {
                    "TableName": self.name,
                    "Item": {"PK": f"PAGE#{page.id}", "SK": "META", "space_id": page.space_id},
                    "ConditionExpression": "attribute_not_exists(PK)",
                }
            },
            self._version_put(version),
        ]
        items += [
            {"Put": {"TableName": self.name, "Item": self._label_item(page, label)}}
            for label in dict.fromkeys(page.labels)
        ]
        try:
            self.client.transact_write_items(TransactItems=items)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "TransactionCanceledException":
                raise AlreadyExistsError("page already exists") from exc
            raise
        self._page_space[page.id] = page.space_id

    def _space_of(self, page_id: str) -> str | None:
        if page_id in self._page_space:
            return self._page_space[page_id]
        pointer = self._get(f"PAGE#{page_id}", "META")
        if pointer is None:
            return None
        self._page_space[page_id] = pointer["space_id"]
        return str(pointer["space_id"])

    def get_page(self, page_id: str) -> Page | None:
        space_id = self._space_of(page_id)
        if space_id is None:
            return None
        item = self._get(f"SPACE#{space_id}", f"PAGE#{page_id}")
        return self._page(item) if item else None

    def commit_version(self, page: Page, version: PageVersion, *, expected_version: int) -> None:
        space_id = self._space_of(page.id) or page.space_id
        update = {
            "Update": {
                "TableName": self.name,
                "Key": {"PK": f"SPACE#{space_id}", "SK": f"PAGE#{page.id}"},
                "UpdateExpression": (
                    "SET #v = :v, title = :t, updated_at = :ua, updated_by = :ub, GSI2SK = :g2"
                ),
                "ConditionExpression": "attribute_exists(PK) AND #v = :expected",
                "ExpressionAttributeNames": {"#v": "version"},
                "ExpressionAttributeValues": {
                    ":v": page.version,
                    ":t": page.title,
                    ":ua": _ts(page.updated_at),
                    ":ub": page.updated_by,
                    ":g2": f"{_ts(page.updated_at)}#{page.id}",
                    ":expected": expected_version,
                },
            }
        }
        try:
            self.client.transact_write_items(TransactItems=[update, self._version_put(version)])
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "TransactionCanceledException":
                raise
            current = self.get_page(page.id)
            raise ConflictError(
                "the page changed since base_version",
                details={
                    "base_version": expected_version,
                    "current_version": current.version if current else None,
                },
            ) from exc

    def update_page_meta(self, page: Page) -> None:
        stored = self.get_page(page.id)
        if stored is None:
            return
        items: list[Item] = [
            {
                "Update": {
                    "TableName": self.name,
                    "Key": {"PK": f"SPACE#{stored.space_id}", "SK": f"PAGE#{page.id}"},
                    "UpdateExpression": (
                        "SET parent_id = :p, #pos = :pos, labels = :l, GSI1PK = :g1, GSI1SK = :g1s"
                    ),
                    "ConditionExpression": "attribute_exists(PK)",
                    "ExpressionAttributeNames": {"#pos": "position"},
                    "ExpressionAttributeValues": {
                        ":p": page.parent_id or "",
                        ":pos": page.position,
                        ":l": list(page.labels),
                        ":g1": _children_pk(stored.space_id, page.parent_id),
                        ":g1s": f"{page.position}#{page.id}",
                    },
                }
            }
        ]
        target = stored.model_copy(update={"labels": page.labels})
        new, old = set(page.labels), set(stored.labels)
        items += [
            {"Put": {"TableName": self.name, "Item": self._label_item(target, label)}}
            for label in sorted(new - old)
        ]
        items += [
            {
                "Delete": {
                    "TableName": self.name,
                    "Key": {"PK": f"PAGE#{page.id}", "SK": f"LABEL#{label}"},
                }
            }
            for label in sorted(old - new)
        ]
        self._transact(items)

    def delete_page(self, page_id: str) -> None:
        space_id = self._space_of(page_id)
        keys: list[tuple[str, str]] = []
        for item in self._partition(f"PAGE#{page_id}", ""):
            keys.append((item["PK"], item["SK"]))
            if item["SK"].startswith("LINKTO#"):
                keys.append((f"LINK#{item['SK'][7:]}", f"FROM#{page_id}"))
        for item in self._partition(f"LINK#{page_id}", "FROM#"):
            keys.append((item["PK"], item["SK"]))
            keys.append((f"PAGE#{item['SK'][5:]}", f"LINKTO#{page_id}"))
        if space_id:
            keys.append((f"SPACE#{space_id}", f"PAGE#{page_id}"))
        self._delete_keys(keys)
        self._page_space.pop(page_id, None)

    def list_pages(self, space_id: str) -> list[Page]:
        pages = [self._page(i) for i in self._partition(f"SPACE#{space_id}", "PAGE#")]
        return sorted(pages, key=lambda p: p.position)

    def list_children(self, space_id: str, parent_id: str | None) -> list[Page]:
        return [self._page(i) for i in self._gsi1(_children_pk(space_id, parent_id))]

    def list_recent(
        self, space_ids: Sequence[str], since: datetime | None, limit: int
    ) -> list[Page]:
        pages: list[Page] = []
        for space_id in dict.fromkeys(space_ids):
            kwargs: dict[str, Any] = {
                "IndexName": "GSI2",
                "ScanIndexForward": False,
                "Limit": limit,
                "KeyConditionExpression": "GSI2PK = :pk",
                "ExpressionAttributeValues": {":pk": f"RECENT#{space_id}"},
            }
            if since is not None:
                kwargs["KeyConditionExpression"] += " AND GSI2SK >= :since"
                kwargs["ExpressionAttributeValues"][":since"] = _ts(since)
            resp = self.table.query(**kwargs)
            pages.extend(self._page(i) for i in resp.get("Items", []))
        pages.sort(key=lambda p: p.updated_at, reverse=True)
        return pages[:limit]

    def list_by_label(self, label: str, space_ids: Sequence[str]) -> list[Page]:
        wanted = set(space_ids)
        pages: list[Page] = []
        for item in self._gsi1(f"LABEL#{label}"):
            if item["space_id"] in wanted:
                page = self.get_page(item["page_id"])
                if page is not None:
                    pages.append(page)
        return pages

    # ---------------------------------------------------------------- versions
    def get_version(self, page_id: str, version: int) -> PageVersion | None:
        return self._load(PageVersion, self._get(f"PAGE#{page_id}", _ver_sk(version)))

    def list_versions(self, page_id: str) -> list[PageVersion]:
        items = self._query(
            KeyConditionExpression="PK = :pk AND begins_with(SK, :p)",
            ExpressionAttributeValues={":pk": f"PAGE#{page_id}", ":p": "VER#"},
            ScanIndexForward=False,
            ConsistentRead=True,
        )
        return [PageVersion.model_validate_json(i["data"]) for i in items]

    # ---------------------------------------------------------------- drafts
    def put_draft(self, draft: Draft) -> None:
        self._put_data(f"PAGE#{draft.page_id}", f"DRAFT#{draft.owner}", draft)

    def get_draft(self, page_id: str, owner: str) -> Draft | None:
        return self._load(Draft, self._get(f"PAGE#{page_id}", f"DRAFT#{owner}"))

    def delete_draft(self, page_id: str, owner: str) -> None:
        self.table.delete_item(Key={"PK": f"PAGE#{page_id}", "SK": f"DRAFT#{owner}"})

    def list_drafts(self, page_id: str) -> list[Draft]:
        return [
            Draft.model_validate_json(i["data"])
            for i in self._partition(f"PAGE#{page_id}", "DRAFT#")
        ]

    # ---------------------------------------------------------------- comments
    def _comment_items(self, page_id: str) -> Iterator[Item]:
        return self._partition(f"PAGE#{page_id}", "COMMENT#")

    def put_comment(self, comment: Comment) -> None:
        sk = f"COMMENT#{_ts(comment.created_at)}#{comment.id}"
        self._put_data(f"PAGE#{comment.page_id}", sk, comment, comment_id=comment.id)

    def _find_comment(self, page_id: str, comment_id: str) -> Item | None:
        return next(
            (i for i in self._comment_items(page_id) if i["comment_id"] == comment_id), None
        )

    def get_comment(self, page_id: str, comment_id: str) -> Comment | None:
        return self._load(Comment, self._find_comment(page_id, comment_id))

    def list_comments(self, page_id: str) -> list[Comment]:
        return [Comment.model_validate_json(i["data"]) for i in self._comment_items(page_id)]

    def delete_comment(self, page_id: str, comment_id: str) -> None:
        item = self._find_comment(page_id, comment_id)
        if item:
            self.table.delete_item(Key={"PK": item["PK"], "SK": item["SK"]})

    # ---------------------------------------------------------------- attachments
    def put_attachment(self, attachment: Attachment) -> None:
        self._put_data(f"PAGE#{attachment.page_id}", f"ATT#{attachment.name}", attachment)

    def get_attachment(self, page_id: str, name: str) -> Attachment | None:
        return self._load(Attachment, self._get(f"PAGE#{page_id}", f"ATT#{name}"))

    def list_attachments(self, page_id: str) -> list[Attachment]:
        return [
            Attachment.model_validate_json(i["data"])
            for i in self._partition(f"PAGE#{page_id}", "ATT#")
        ]

    def delete_attachment(self, page_id: str, name: str) -> None:
        self.table.delete_item(Key={"PK": f"PAGE#{page_id}", "SK": f"ATT#{name}"})

    # ---------------------------------------------------------------- locks
    def acquire_lock(self, lock: Lock, now: datetime) -> Lock:
        expires = Decimal(str(lock.expires_at.timestamp()))
        try:
            self.table.put_item(
                Item={
                    "PK": f"PAGE#{lock.page_id}",
                    "SK": "LOCK",
                    "user_id": lock.user_id,
                    "expires": expires,
                    "ttl": int(lock.expires_at.timestamp()) + 3600,
                    "data": lock.model_dump_json(),
                },
                ConditionExpression=(
                    "attribute_not_exists(PK) OR expires <= :now OR user_id = :uid"
                ),
                ExpressionAttributeValues={
                    ":now": Decimal(str(now.timestamp())),
                    ":uid": lock.user_id,
                },
            )
            return lock
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
        current = self.get_lock(lock.page_id, now)
        return current or lock

    def get_lock(self, page_id: str, now: datetime) -> Lock | None:
        lock = self._load(Lock, self._get(f"PAGE#{page_id}", "LOCK"))
        return lock if lock and lock.expires_at > now else None

    def release_lock(self, page_id: str, user_id: str) -> None:
        try:
            self.table.delete_item(
                Key={"PK": f"PAGE#{page_id}", "SK": "LOCK"},
                ConditionExpression="user_id = :uid",
                ExpressionAttributeValues={":uid": user_id},
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise

    # ---------------------------------------------------------------- links
    def set_links(self, source_page_id: str, target_page_ids: Sequence[str]) -> None:
        old = {i["SK"][7:] for i in self._partition(f"PAGE#{source_page_id}", "LINKTO#")}
        new = set(target_page_ids)
        with self.table.batch_writer() as batch:
            for target in old - new:
                batch.delete_item(Key={"PK": f"PAGE#{source_page_id}", "SK": f"LINKTO#{target}"})
                batch.delete_item(Key={"PK": f"LINK#{target}", "SK": f"FROM#{source_page_id}"})
            for target in new - old:
                batch.put_item(Item={"PK": f"PAGE#{source_page_id}", "SK": f"LINKTO#{target}"})
                batch.put_item(Item={"PK": f"LINK#{target}", "SK": f"FROM#{source_page_id}"})

    def list_backlinks(self, target_page_id: str) -> list[str]:
        return sorted(i["SK"][5:] for i in self._partition(f"LINK#{target_page_id}", "FROM#"))

    # ---------------------------------------------------------------- tokens
    def put_token(self, token: Token) -> None:
        data = token.model_dump_json()
        self._transact(
            [
                {
                    "Put": {
                        "TableName": self.name,
                        "Item": {
                            "PK": f"USER#{token.user_id}",
                            "SK": f"TOKEN#{token.token_hash}",
                            "data": data,
                        },
                    }
                },
                {
                    "Put": {
                        "TableName": self.name,
                        "Item": {
                            "PK": f"TOKENHASH#{token.token_hash}",
                            "SK": "TOKEN",
                            "data": data,
                        },
                    }
                },
            ]
        )

    def get_token(self, token_hash: str) -> Token | None:
        return self._load(Token, self._get(f"TOKENHASH#{token_hash}", "TOKEN"))

    def list_tokens(self, user_id: str) -> list[Token]:
        return [
            Token.model_validate_json(i["data"])
            for i in self._partition(f"USER#{user_id}", "TOKEN#")
        ]

    def delete_token(self, user_id: str, token_hash: str) -> None:
        self._delete_keys(
            [(f"USER#{user_id}", f"TOKEN#{token_hash}"), (f"TOKENHASH#{token_hash}", "TOKEN")]
        )

    # ---------------------------------------------------------------- templates
    def put_template(self, template: Template) -> None:
        self._put_data(f"SPACE#{template.space_id}", f"TEMPLATE#{template.name}", template)

    def list_templates(self, space_id: str) -> list[Template]:
        return [
            Template.model_validate_json(i["data"])
            for i in self._partition(f"SPACE#{space_id}", "TEMPLATE#")
        ]

    def delete_template(self, space_id: str, name: str) -> None:
        self.table.delete_item(Key={"PK": f"SPACE#{space_id}", "SK": f"TEMPLATE#{name}"})

    # ---------------------------------------------------------------- counters
    def incr_counter(self, key: str, *, ttl_seconds: int) -> int:
        resp = self.table.update_item(
            Key={"PK": f"COUNTER#{key}", "SK": "COUNTER"},
            UpdateExpression="ADD #c :one SET #ttl = if_not_exists(#ttl, :ttl)",
            ExpressionAttributeNames={"#c": "count", "#ttl": "ttl"},
            ExpressionAttributeValues={":one": 1, ":ttl": int(time.time()) + ttl_seconds},
            ReturnValues="UPDATED_NEW",
        )
        return int(resp["Attributes"]["count"])
