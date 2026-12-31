"""MCP与CLI共用的文档/评论请求窗口；合法参数由schema生成说明。"""

from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class DocumentReadOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    page_numbers: list[int] | None = Field(
        default=None, description="原件物理页号，从1开始；不填读全部预算内页面。"
    )
    include_ocr: bool | None = Field(
        default=None, description="false禁止云OCR；true也增强疑似缺正文页；未填只补空文字层。"
    )
    storage_allowed: bool = Field(default=True, description="false禁止持久处理快照；本地读取仍需显式根目录授权。")

    @field_validator("page_numbers")
    @classmethod
    def valid_pages(cls, value):
        if value is not None and (not value or len(value) != len(set(value)) or any(n < 1 for n in value)):
            raise ValueError("page_numbers_must_be_unique_positive_integers")
        return value


class TaskLimitOptions(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    queue_timeout_s: float = Field(default=3600, gt=0, le=604800, description='排队期限，不消耗执行预算。')
    user_wait_timeout_s: float = Field(default=86400, gt=0, le=604800, description='用户交互等待期限；不自动处理验证码。')
    overall_timeout_s: float = Field(default=86400, gt=0, le=604800, description='本次任务绝对授权期限，包含全部阶段。')
    progress_timeout_s: float | None = Field(default=None, ge=1, le=3600, description='显式允许真实完成块进展续期；心跳不续期，始终受overall约束。')


class MediaReadOptions(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    visual_output: Literal['model','frames','both'] = Field(default='model', description='frames 只交本地抽帧供宿主看图；both 另做模型分析；model 保留原分析策略。')
    sampling: Literal['scene','uniform'] = Field(default='scene', description='分时段优先画面变化或均匀抽样。明确秒点优先。')
    max_frames: int = Field(default=8, ge=1, le=32)
    frame_times_s: list[float] | None = Field(default=None, description='明确疑点的秒位置；未填按全片增量采样。')
    image_max_side: int = Field(default=640, ge=640, le=1920)
    video_height: int = Field(default=480, ge=480, le=1080, description='明确需要细节时提高下载分辨率；下载大小保护不变。')

    @field_validator('frame_times_s')
    @classmethod
    def valid_times(cls, value):
        import math
        if value is not None and (not value or any(not math.isfinite(x) or x < 0 for x in value) or len(set(value)) != len(value)):
            raise ValueError('invalid_frame_times')
        return value


class BiliReplyPosition(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    root: str = Field(pattern=r'^[0-9]{1,24}$')
    total: int = Field(ge=1, le=2147483647)
    page: int = Field(ge=1, le=100000)
    offset: int = Field(ge=0, le=19)
    read: int = Field(ge=0)


class BiliPosition(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    bvid: str = Field(max_length=32)
    order: Literal['relevance','time']
    prior_count: int = Field(ge=0)
    next_root: int | None = Field(ge=0, le=2**63-1)
    pending: list[BiliReplyPosition]
    seen_ids: list[Annotated[str, Field(pattern=r'^[0-9]{1,24}$')]] = Field(default_factory=list)
    # A separate pinned thread may fill the last slot before any regular root.
    pinned_ids: list[Annotated[str, Field(pattern=r'^[0-9]{1,24}$')]] = Field(default_factory=list, max_length=100)
    page_ids: list[Annotated[str, Field(pattern=r'^[0-9]{1,24}$')]] = Field(default_factory=list, max_length=100)
    page_size: int | None = Field(default=None, ge=1, le=20)


class YouTubeReplyPosition(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    root: str = Field(min_length=1, max_length=256)
    token: str = Field(default='', max_length=4096)
    total: int = Field(ge=1)
    read: int = Field(ge=0)


class YouTubePosition(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    video_id: str = Field(min_length=1, max_length=64)
    order: Literal['relevance', 'time']
    next_root: str | None = Field(max_length=4096)
    pending: list[YouTubeReplyPosition]
    seen_ids: list[str] = Field(default_factory=list)


class CommentReadOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    v2ex_page: int = Field(default=1, ge=1)
    v2ex_offset: int = Field(default=0, ge=0)
    youtube_continue: YouTubePosition | None = Field(default=None, description='仅同一视频、排序，原样传回 comments_metadata.continuation。')
    bilibili_continue: BiliPosition | None = Field(default=None, description='仅B站，原样传回同视频同排序的 comments_metadata.continuation。只返回下一窗口，按评论ID合并。')
    root_limit: int = Field(default=20, ge=1)
    reply_limit: int = Field(default=10, ge=0)
    total_limit: int = Field(default=100, ge=1)
    max_pages: int = Field(default=5, ge=1)
    order: Literal["relevance", "time"] = "relevance"
    query: str = Field(default="", max_length=500, description="本次研究问题/线索，用于可解释筛选；不是事实可信度。")
    view_limit: int = Field(default=12, ge=1, le=50)
    include_images: bool = True
    include_ocr: bool = False
    include_transcript: bool = False
    media_limit: int = Field(default=20, ge=1)


def normalized_options(model, value):
    return model.model_validate(value.model_dump() if hasattr(value, "model_dump") else value or {}).model_dump()
