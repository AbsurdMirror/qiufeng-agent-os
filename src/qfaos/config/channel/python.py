from typing import Annotated

from pydantic import BaseModel, Field

from src.domain.doc_decorators import qfaos_doc

@qfaos_doc.config(
    id="Config.channel.Python",
    title="Config.channel.Python",
    group="配置类",
    order=22,
    summary="Python 直接调用渠道配置，用于编写测试程序或自动化脚本。",
)
class Python(BaseModel):
    """Python 直接调用渠道配置。"""

    default_user_id: Annotated[
        str,
        Field(default="python-test-user", min_length=1, description="默认测试用户 ID"),
    ] = "python-test-user"
    
    default_conversation_id: Annotated[
        str,
        Field(default="python-test-conv", min_length=1, description="默认测试会话 ID"),
    ] = "python-test-conv"
