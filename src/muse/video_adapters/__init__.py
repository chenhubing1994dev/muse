"""Replaceable video execution adapters; Muse Commander owns scheduling."""
from .base import VideoAdapter
from .chengfeng_videocut import ChengfengVideoCutAdapter

__all__ = ["VideoAdapter", "ChengfengVideoCutAdapter"]
