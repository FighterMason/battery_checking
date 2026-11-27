"""照片授权读取（需求 §14.3：每次请求校验权限，不暴露物理路径）。"""
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core import errors
from app.core.permission import Actor, get_current_user
from app.domain.audit import service as audit
from app.domain.image.models import TaskImage
from app.infra.db import get_db
from app.infra.storage.base import get_storage

router = APIRouter(tags=["Task"])


@router.get("/images/{image_id}/file")
def image_file(
    image_id: str,
    variant: str = Query(default="thumbnail", pattern="^(original|thumbnail)$"),
    actor: Actor = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    image = db.get(TaskImage, image_id)
    if image is None:
        raise errors.resource_not_found("照片不存在")

    if variant == "original":
        data = get_storage().get(image.storageKey)
        media_type = image.mimeType
        audit.emit(db, actor_type="USER", actor_id=actor.actor_id,
                   action="image.downloaded", object_type="image",
                   object_id=image.id, summary={"taskId": image.taskId})
    else:
        if not image.thumbnailKey:
            raise errors.resource_not_found("缩略图不存在")
        data = get_storage().get(image.thumbnailKey)
        media_type = "image/jpeg"

    return Response(content=data, media_type=media_type,
                    headers={"Cache-Control": "private, max-age=60"})
