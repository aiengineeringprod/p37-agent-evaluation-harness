"""Durable evaluation runs and reports in PostgreSQL.

One row per run holds the full record, including the report and its content hash. The unique
(tenant, idempotency key) constraint makes replay safe, and the stored fingerprint rejects a reused key
with a different payload. A run still `in_progress` past the stale window is reconciled to
`unknown_outcome` and never reported as a pass.
"""
from __future__ import annotations  # defers annotations: a class in this module defines a method named list

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, String, UniqueConstraint, func, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .contracts import DomainError, ErrorInfo, EvalRun


class Base(DeclarativeBase):
    pass


class EvalRunRow(Base):
    __tablename__ = "eval_runs"
    __table_args__ = (UniqueConstraint("tenant_id", "idempotency_key", name="uq_run_idempotency"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24))
    report_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    record: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Store:
    def __init__(self, url: str, stale_after_seconds: float = 300.0):
        self.engine: AsyncEngine = create_async_engine(url, pool_pre_ping=True)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.stale_after = stale_after_seconds

    async def initialize(self) -> None:
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    async def ready(self) -> None:
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def close(self) -> None:
        await self.engine.dispose()

    def _row(self, run: EvalRun, fingerprint: str) -> EvalRunRow:
        return EvalRunRow(
            id=str(run.id),
            tenant_id=run.tenant_id,
            idempotency_key=run.idempotency_key,
            fingerprint=fingerprint,
            status=run.status,
            report_sha256=run.report.content_sha256 if run.report else None,
            created_at=run.created_at,
            record=run.model_dump(mode="json"),
        )

    async def begin(self, run: EvalRun, fingerprint: str) -> tuple[EvalRun, bool]:
        """Insert the in-progress run, or return the existing run for this tenant and key."""
        try:
            async with self.sessions() as session, session.begin():
                session.add(self._row(run, fingerprint))
            return run, True
        except IntegrityError:
            async with self.sessions() as session:
                existing = (
                    await session.execute(
                        select(EvalRunRow).where(
                            EvalRunRow.tenant_id == run.tenant_id,
                            EvalRunRow.idempotency_key == run.idempotency_key,
                        )
                    )
                ).scalar_one()
            if existing.fingerprint != fingerprint:
                raise DomainError(
                    409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key was used with a different payload"
                ) from None
            return await self._reconcile(existing), False

    async def finish(self, run: EvalRun) -> None:
        async with self.sessions() as session, session.begin():
            row = await session.get(EvalRunRow, str(run.id))
            if row is None:
                raise DomainError(500, "INTERNAL_FAILURE", "Evaluation run record disappeared")
            row.status = run.status
            row.report_sha256 = run.report.content_sha256 if run.report else None
            row.record = run.model_dump(mode="json")

    async def get(self, run_id: UUID | str, tenant_id: str) -> EvalRun:
        async with self.sessions() as session:
            row = await session.get(EvalRunRow, str(run_id))
        if row is None or row.tenant_id != tenant_id:
            raise DomainError(404, "RUN_NOT_FOUND", "No evaluation run with that ID in this tenant")
        return await self._reconcile(row)

    async def list(self, tenant_id: str, limit: int = 20) -> list[EvalRun]:
        async with self.sessions() as session:
            rows = (
                (
                    await session.execute(
                        select(EvalRunRow)
                        .where(EvalRunRow.tenant_id == tenant_id)
                        .order_by(EvalRunRow.created_at.desc())
                        .limit(limit)
                    )
                )
                .scalars()
                .all()
            )
        return [EvalRun.model_validate(row.record) for row in rows]

    async def latest_completed(self, tenant_id: str, dataset_version: str) -> EvalRun | None:
        """The most recent completed run on the same dataset: the default baseline."""
        for run in await self.list(tenant_id, limit=50):
            if run.status == "completed" and run.dataset_version == dataset_version:
                return run
        return None

    async def _reconcile(self, row: EvalRunRow) -> EvalRun:
        run = EvalRun.model_validate(row.record)
        age = (datetime.now(UTC) - run.created_at).total_seconds()
        if run.status != "in_progress" or age <= self.stale_after:
            return run
        run.status = "unknown_outcome"
        run.completed_at = datetime.now(UTC)
        run.error = ErrorInfo(
            category="unknown_remote_outcome",
            code="HARNESS_INTERRUPTED",
            message="Harness stopped before a terminal checkpoint; outcome is unknown",
            retryable=False,
        )
        async with self.sessions() as session, session.begin():
            stored = await session.get(EvalRunRow, row.id)
            if stored is not None and stored.status == "in_progress":
                stored.status = run.status
                stored.record = run.model_dump(mode="json")
        return run
