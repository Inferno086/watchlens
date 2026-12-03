"""Plain data records shared by the parser, the analyser and the report."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


@dataclass
class Watch:
    time: datetime                 # timezone-aware
    video_id: Optional[str]        # None when the video was removed/private and no URL is left
    title: str
    channel: Optional[str]         # None for removed videos
    channel_id: Optional[str]
    product: str = "YouTube"       # "YouTube" or "YouTube Music"
    is_ad: bool = False

    @property
    def removed(self) -> bool:
        return self.channel is None

    @property
    def is_music(self) -> bool:
        return self.product == "YouTube Music"


@dataclass
class Search:
    time: datetime
    query: str


@dataclass
class Subscription:
    channel_id: str
    title: str


@dataclass
class Message:
    """A comment you wrote, or a live-chat message you sent."""
    id: str
    time: Optional[datetime]
    video_id: Optional[str]
    text: str
    kind: str                      # "comment" or "chat"


@dataclass
class PlaylistItem:
    video_id: str
    added: Optional[datetime]


@dataclass
class LibrarySong:
    video_id: str
    title: str
    artist: str


@dataclass
class Upload:
    video_id: str
    title: str
    category: str
    privacy: str
    created: Optional[datetime]
    duration_s: int


@dataclass
class Bundle:
    """Everything loaded from one export."""
    watches: List[Watch] = field(default_factory=list)
    searches: List[Search] = field(default_factory=list)
    subscriptions: List[Subscription] = field(default_factory=list)
    messages: List[Message] = field(default_factory=list)
    playlists: Dict[str, List[PlaylistItem]] = field(default_factory=dict)
    library: List[LibrarySong] = field(default_factory=list)
    uploads: List[Upload] = field(default_factory=list)
    own_channel: Optional[str] = None
    posts_viewed: int = 0
    playables: Counter = field(default_factory=Counter)   # game name -> times played
    sources: List[str] = field(default_factory=list)      # files we actually used
    warnings: List[str] = field(default_factory=list)
    has_subscriptions_file: bool = False
