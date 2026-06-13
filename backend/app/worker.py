"""后台 worker，消费 classification_jobs 队列，调 MiniMax-M3 复审。

运行方式：systemd inbox-worker.service，独立于 web 进程。
如果 MINIMAX_API_KEY 为空，worker 马上退出，规则分类继续用。
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))  # .../backend

from sqlalchemy.orm import selectinload  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.llm import MinimaxClient, MinimaxError  # noqa: E402
from app.models import ClassificationJob, Item  # noqa: E402

logger = logging.getLogger("inbox.worker")

MAX_ATTEMPTS = 3
JOB_POLL_INTERVAL = 2.0
JOB_THROTTLE = 0.5

# 阈值：规则分类置信度低于此值才入队队（除图片外）
LOW_CONF_THRESHOLD = 0.6
# 短文本阈值：少于此长度且高置信度则不走 AI，省费
SHORT_TEXT_LEN = 30


def _should_enqueue(item: Item) -> tuple[bool, str]:
    """决定是否需要 AI 复审。返回 (enqueue, reason)。"""
    if item.is_vault:
        return False, "vault"
    if item.content_type in ("image", "mixed"):
        return True, "image"
    text = (item.text_content or "").strip()
    if not text:
        return False, "no_text"
    if len(text) < SHORT_TEXT_LEN and (item.confidence or 0.0) >= LOW_CONF_THRESHOLD:
        return False, "short_high_conf"
    if (item.confidence or 0.0) < LOW_CONF_THRESHOLD:
        return True, "rule_low_confidence"
    return False, "rule_high_conf"


def enqueue_for_item(db, item: Item) -> None:
    """损件入队辅助：外部模块可以调用。若不需要复审，什么都不做。"""
    should, reason = _should_enqueue(item)
    if not should:
        return
    db.add(ClassificationJob(item_id=item.id, status="pending", reason=reason))
    item.llm_status = "pending"


def _apply_result(item: Item, result: dict) -> None:
    item.llm_category = result.get("category", "misc")
    item.llm_tags = json.dumps(result.get("tags", []), ensure_ascii=False)
    item.llm_summary = result.get("summary", "")[:300]
    item.llm_processed_at = datetime.utcnow()
    item.llm_status = "done"

    new_cat = result.get("category", "")
    new_conf = result.get("confidence", 0.0)
    cur_conf = item.confidence or 0.0
    # 仅当 LLM 置信度明显高于规则时，覆盖分类
    if new_cat and new_cat != item.category and new_conf >= max(cur_conf + 0.15, 0.7):
        item.category = new_cat
        item.confidence = new_conf

    # 检出凭据：加个 tag。M4 不自动升级为 vault（需重加密）
    if result.get("contains_secrets"):
        try:
            tags = json.loads(item.llm_tags) if item.llm_tags else []
        except Exception:
            tags = []
        if "contains_secrets" not in tags:
            tags.append("contains_secrets")
            item.llm_tags = json.dumps(tags, ensure_ascii=False)


def process_one(db, job: ClassificationJob, client: MinimaxClient) -> None:
    item = (
        db.query(Item)
        .options(selectinload(Item.assets))
        .filter(Item.id == job.item_id)
        .first()
    )
    if not item:
        job.status = "skipped"
        job.last_error = "item gone"
        return

    should, reason = _should_enqueue(item)
    if not should:
        job.status = "skipped"
        job.last_error = reason
        item.llm_status = "skipped"
        return

    item.llm_status = "running"
    db.commit()

    try:
        upload_root = Path(settings.inbox_upload_dir)
        if item.content_type in ("image", "mixed"):
            asset = next(
                (a for a in item.assets if a.kind == "image" and a.role == "main"),
                None,
            )
            if asset:
                img_path = upload_root / asset.file_path
                result = client.describe_image(str(img_path), hint=item.text_content or "")
            else:
                result = client.classify_text(item.text_content or "")
        else:
            result = client.classify_text(item.text_content or "")

        _apply_result(item, result)
        job.status = "done"
        job.last_error = None
    except MinimaxError as e:
        job.last_error = str(e)[:500]
        if job.attempt + 1 >= MAX_ATTEMPTS:
            job.status = "failed"
            item.llm_status = "failed"
        logger.warning("job %d attempt %d failed: %s", job.id, job.attempt + 1, e)
    except Exception as e:
        job.last_error = "internal: " + str(e)[:400]
        job.status = "failed"
        item.llm_status = "failed"
        logger.exception("job %d internal error", job.id)
    finally:
        job.attempt = (job.attempt or 0) + 1


def main() -> int:
    logging.basicConfig(
        level=os.environ.get("INBOX_LOG_LEVEL", "INFO"),
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )

    if not settings.minimax_api_key:
        logger.info("MINIMAX_API_KEY 未设置，worker 退出。仅依赖规则分类。")
        return 0

    client = MinimaxClient.from_settings()
    logger.info(
        "worker started, model=%s, base=%s",
        client.model, client.base_url,
    )

    while True:
        db = SessionLocal()
        try:
            job = (
                db.query(ClassificationJob)
                .filter(ClassificationJob.status == "pending")
                .order_by(ClassificationJob.created_at)
                .first()
            )
            if not job:
                time.sleep(JOB_POLL_INTERVAL)
                continue

            job.status = "running"
            db.commit()
            process_one(db, job, client)
            db.commit()
        except Exception:
            logger.exception("worker loop error")
            try:
                db.rollback()
            except Exception:
                pass
        finally:
            db.close()

        time.sleep(JOB_THROTTLE)


if __name__ == "__main__":
    sys.exit(main())
