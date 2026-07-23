"""Account-level reading list endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.routers.articles import _build_article_response
from src.api.routers.auth import get_current_user
from src.api.schemas import SavedArticleCreate, SavedArticleResponse, SavedArticleUpdate
from src.db.models import Article, SavedArticle, User

router = APIRouter(prefix="/saved-articles", tags=["Reading list"])


async def _response(saved: SavedArticle) -> SavedArticleResponse:
    article = await Article.get(saved.article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Saved article no longer exists")
    return SavedArticleResponse(
        id=str(saved.id),
        article=await _build_article_response(article),
        note=saved.note,
        tags=saved.tags,
        is_read=saved.is_read,
        created_at=str(saved.created_at),
        updated_at=str(saved.updated_at),
    )


@router.get("", response_model=list[SavedArticleResponse])
async def list_saved_articles(user: User = Depends(get_current_user)):
    entries = (
        await SavedArticle.find({"user_id": str(user.id)})
        .sort(-SavedArticle.created_at)  # type: ignore[operator]
        .to_list()
    )
    responses = []
    for entry in entries:
        try:
            responses.append(await _response(entry))
        except HTTPException:
            continue
    return responses


@router.post("", response_model=SavedArticleResponse, status_code=status.HTTP_201_CREATED)
async def save_article(payload: SavedArticleCreate, user: User = Depends(get_current_user)):
    article = await Article.get(payload.article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    existing = await SavedArticle.find_one(
        {"user_id": str(user.id), "article_id": payload.article_id}
    )
    if existing:
        return await _response(existing)
    saved = SavedArticle(
        user_id=str(user.id),
        article_id=payload.article_id,
        note=payload.note,
        tags=payload.tags,
    )
    await saved.insert()
    return await _response(saved)


@router.patch("/{saved_id}", response_model=SavedArticleResponse)
async def update_saved_article(
    saved_id: str,
    payload: SavedArticleUpdate,
    user: User = Depends(get_current_user),
):
    saved = await SavedArticle.get(saved_id)
    if not saved or saved.user_id != str(user.id):
        raise HTTPException(status_code=404, detail="Saved article not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(saved, field, value)
    await saved.save()
    return await _response(saved)


@router.delete("/{article_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_saved_article(article_id: str, user: User = Depends(get_current_user)):
    saved = await SavedArticle.find_one({"user_id": str(user.id), "article_id": article_id})
    if not saved:
        raise HTTPException(status_code=404, detail="Saved article not found")
    await saved.delete()
