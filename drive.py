import os
import sys
import mimetypes
from typing import Optional, Dict, Tuple, List

from google.auth.transport.requests import Request, AuthorizedSession
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from photos_client import PhotosClient
import constants


def get_photos_service():
    """
    Authenticate and return a lightweight Photos client + an AuthorizedSession.
    """

    creds = None
    if os.path.exists(constants.TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(
            constants.TOKEN_FILE, constants.SCOPES
        )

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(constants.CREDENTIALS_FILE):
                sys.exit(
                    f"Missing {constants.CREDENTIALS_FILE}. Download your OAuth client JSON and save it here."
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                constants.CREDENTIALS_FILE, constants.SCOPES
            )
            creds = flow.run_local_server(port=0)
        with open(constants.TOKEN_FILE, "w") as f:
            f.write(creds.to_json())

    session = AuthorizedSession(creds)
    return PhotosClient(session), session


def find_album_by_title(photos: PhotosClient, title: str) -> Optional[dict]:

    page_token = None
    while True:
        resp = photos.albums_list(page_size=50, page_token=page_token)
        for album in resp.get("albums", []):
            if album.get("title") == title:
                return album
        page_token = resp.get("nextPageToken")
        if not page_token:
            return None


def get_or_create_album(photos: PhotosClient, title: str) -> dict:
    existing = find_album_by_title(photos, title)
    if existing:
        return existing
    return photos.albums_create(title)


def list_album_filenames(photos: PhotosClient, album_id: str) -> set:
    names = set()
    page_token = None
    while True:
        resp = photos.media_items_search(
            album_id=album_id, page_size=100, page_token=page_token
        )
        for item in resp.get("mediaItems", []):
            fn = item.get("filename")
            if fn:
                names.add(fn)
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return names


def upload_bytes_get_token(
    session: AuthorizedSession, local_path: str, mime_type: str, display_name: str
) -> str:
    with open(local_path, "rb") as fh:
        data = fh.read()
    headers = {
        "Content-Type": "application/octet-stream",
        "X-Goog-Upload-Protocol": "raw",
        "X-Goog-Upload-Content-Type": mime_type,
        "X-Goog-Upload-File-Name": display_name,
    }
    resp = session.post(constants.UPLOADS_URL, data=data, headers=headers)
    resp.raise_for_status()
    token = resp.text.strip()
    if not token:
        raise RuntimeError("Empty upload token; check auth scopes and API enablement.")
    return token


def batch_create_media_items(
    photos: PhotosClient, items: List[Tuple[str, str]], album_id: Optional[str] = None
):
    for i in range(0, len(items), constants.BATCH_CREATE_LIMIT):
        chunk = items[i : i + constants.BATCH_CREATE_LIMIT]
        new_media_items = [
            {
                "description": "",
                "simpleMediaItem": {
                    "fileName": fname,
                    "uploadToken": token,
                },
            }
            for (token, fname) in chunk
        ]
        resp = photos.media_items_batch_create(new_media_items, album_id=album_id)
        for r in resp.get("newMediaItemResults", []):
            status = r.get("status", {})
            code = status.get("code", 0)
            msg = status.get("message", "Success")
            fname = (r.get("mediaItem") or {}).get("filename") or r.get(
                "uploadToken", ""
            )
            if code:
                print(f"[ERR] {fname}: {code} {msg}")
            else:
                mid = (r.get("mediaItem") or {}).get("id")
                print(f"[OK] {fname}: mediaItem {mid}")


def ensure_album_for_relpath(
    photos_client: PhotosClient,
    album_cache: Dict[str, str],
    rel_parts: List[str],
) -> str:
    title = "".join(rel_parts)
    if title in album_cache:
        return album_cache[title]
    album = get_or_create_album(photos_client, title)
    album_cache[title] = album["id"]
    return album["id"]


def sync_local_images_to_google_photos(
    photos: PhotosClient,
    session: AuthorizedSession,
    local_root: str,
    allowed_exts: Tuple[str, ...] = constants.DEFAULT_EXTS,
    skip_existing_filenames: bool = True,
) -> None:

    if not os.path.isdir(local_root):
        raise NotADirectoryError(local_root)

    album_cache: Dict[str, str] = {}

    for dirpath, _, filenames in os.walk(local_root):
        rel = os.path.relpath(dirpath, local_root)
        rel_parts = [] if rel == "." else rel.split(os.sep)
        if not rel_parts:
            continue

        album_id = ensure_album_for_relpath(photos, album_cache, rel_parts)

        existing_names = (
            list_album_filenames(photos, album_id) if skip_existing_filenames else set()
        )
        to_create: List[Tuple[str, str]] = []

        for fname in filenames:
            ext = os.path.splitext(fname)[1].lower()
            if ext not in allowed_exts:
                continue
            if skip_existing_filenames and fname in existing_names:
                print(f"[SKIP] {fname} already in album")
                continue

            local_path = os.path.join(dirpath, fname)
            mime, _ = mimetypes.guess_type(local_path)
            mime = mime or "application/octet-stream"

            try:
                token = upload_bytes_get_token(session, local_path, mime, fname)
                to_create.append((token, fname))
            except Exception as e:
                print(f"[ERR] Upload bytes failed for {local_path}: {e}")

        if to_create:
            try:
                batch_create_media_items(photos, to_create, album_id=album_id)
            except Exception as e:
                print(f"[ERR] batchCreate failed for album {album_id}: {e}")
