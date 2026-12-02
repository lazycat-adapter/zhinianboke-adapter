"""Stop platform operations when an account needs verification by its owner."""

from loguru import logger
from sqlalchemy import select

from common.db.session import async_session_maker
from common.models.xy_account import XYAccount

MESSAGE = "请在闲鱼官方客户端手动完成验证，然后更新登录状态并在账号管理中重新启用账号。"


class ManualVerificationRequired(RuntimeError):
    pass


async def pause_account(account_id: str, owner_id: int | None = None) -> None:
    """Persist the pause only when the account identity is unambiguous."""
    if not account_id:
        return
    async with async_session_maker() as session:
        statement = select(XYAccount).where(XYAccount.account_id == account_id)
        if owner_id is not None:
            statement = statement.where(XYAccount.owner_id == owner_id)
        records = (await session.scalars(statement.limit(2).with_for_update())).all()
        if len(records) == 1:
            records[0].status = "disabled"
            records[0].disable_reason = MESSAGE
            await session.commit()
    logger.warning("【{}】{}", account_id, MESSAGE)
