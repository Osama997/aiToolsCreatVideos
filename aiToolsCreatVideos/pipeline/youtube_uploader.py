from __future__ import annotations

import os
import time

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from models.script import VideoFormat, VideoScript


SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


class YouTubeUploader:
    def __init__(self, client_secret_file: str, token_file: str = "youtube_token.json"):
        self.client_secret_file = client_secret_file
        self.token_file = token_file
        self._youtube = None

    def authenticate(self):
        """OAuth2 flow: load saved token or open browser for first-time auth."""
        creds = None

        if os.path.exists(self.token_file):
            creds = Credentials.from_authorized_user_file(self.token_file, SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(self.client_secret_file):
                    raise FileNotFoundError(
                        f"YouTube client secret file not found: {self.client_secret_file}\n"
                        "Download it from Google Cloud Console → APIs & Services → Credentials"
                    )
                flow = InstalledAppFlow.from_client_secrets_file(
                    self.client_secret_file, SCOPES
                )
                creds = flow.run_local_server(port=0)

            with open(self.token_file, "w") as f:
                f.write(creds.to_json())

        self._youtube = build("youtube", "v3", credentials=creds)

    def upload(
        self,
        script: VideoScript,
        video_file: str,
        privacy: str = "private",
    ) -> str:
        """Upload video to YouTube. Returns video URL."""
        if self._youtube is None:
            self.authenticate()

        # Add #Shorts to description for short videos
        description = script.description
        if script.format == VideoFormat.SHORT and "#Shorts" not in description:
            description += "\n\n#Shorts"

        body = {
            "snippet": {
                "title": script.title[:100],  # YouTube max title length
                "description": description,
                "tags": script.tags[:30],      # YouTube max 30 tags
                "categoryId": "22",            # People & Blogs
                "defaultLanguage": script.language.value,
                "defaultAudioLanguage": script.language.value,
            },
            "status": {
                "privacyStatus": privacy,
                "selfDeclaredMadeForKids": False,
            },
        }

        media = MediaFileUpload(
            video_file,
            mimetype="video/mp4",
            resumable=True,
            chunksize=10 * 1024 * 1024,  # 10MB chunks
        )

        request = self._youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
        )

        print("    Uploading", end="", flush=True)
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                pct = int(status.progress() * 100)
                print(f"\r    Uploading... {pct}%", end="", flush=True)

        video_id = response["id"]
        url = f"https://youtube.com/watch?v={video_id}"
        print(f"\r    Upload complete: {url}")
        return url
