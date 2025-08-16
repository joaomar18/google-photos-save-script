from typing import Optional, Dict, Tuple, List
from google.auth.transport.requests import Request, AuthorizedSession
import constants


class PhotosClient:
    """Tiny wrapper for Google Photos REST endpoints using an AuthorizedSession."""

    def __init__(self, session: AuthorizedSession):
        self.session = session

    def albums_list(self, page_size: int = 50, page_token: Optional[str] = None) -> dict:
        params = {"pageSize": page_size}
        if page_token:
            params["pageToken"] = page_token
        resp = self.session.get(f"{constants.PHOTOS_BASE}/albums", params=params)
        resp.raise_for_status()
        return resp.json()

    def albums_create(self, title: str) -> dict:
        body = {"album": {"title": title}}
        resp = self.session.post(f"{constants.PHOTOS_BASE}/albums", json=body)
        resp.raise_for_status()
        return resp.json()

    def media_items_search(self, album_id: str, page_size: int = 100, page_token: Optional[str] = None) -> dict:
        body = {"albumId": album_id, "pageSize": page_size}
        if page_token:
            body["pageToken"] = page_token
        resp = self.session.post(f"{constants.PHOTOS_BASE}/mediaItems:search", json=body)
        resp.raise_for_status()
        return resp.json()

    def media_items_batch_create(self, new_media_items: List[dict], album_id: Optional[str] = None) -> dict:
        body = {"newMediaItems": new_media_items}
        if album_id:
            body["albumId"] = album_id
        resp = self.session.post(f"{constants.PHOTOS_BASE}/mediaItems:batchCreate", json=body)
        resp.raise_for_status()
        return resp.json()
