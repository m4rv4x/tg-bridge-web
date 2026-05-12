"""Connexion SQLite et helpers."""

from pathlib import Path
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import select
from .models import Base, Rule
from .config import settings

Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)

engine = create_async_engine(f"sqlite+aiosqlite:///{settings.db_path}", echo=False)
async_session = async_sessionmaker(engine, expire_on_commit=False)


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_rules(db: AsyncSession) -> list[Rule]:
    result = await db.execute(select(Rule))
    return result.scalars().all()


async def get_enabled_rules(db: AsyncSession) -> list[Rule]:
    result = await db.execute(select(Rule).where(Rule.enabled == True))
    return result.scalars().all()
