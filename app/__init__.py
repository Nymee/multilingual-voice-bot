"""
Insurance Voice Bot - Multilingual Voice Assistant for Insurance Services
"""

__version__ = "1.0.0"
__author__ = "Insurance Bot Team"

from app.config import config, get_config
from app.session import SessionManager, InsuranceSession
from app.bot import InsuranceBot

__all__ = [
    "config",
    "get_config",
    "SessionManager",
    "InsuranceSession",
    "InsuranceBot"
]