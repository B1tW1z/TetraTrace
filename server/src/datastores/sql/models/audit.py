# TetraTrace — b1tw1z:3
# Copyright 2026 TetraTrace contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Audit log: who did what, when, from where."""

from typing import Optional

from sqlalchemy import ForeignKey, Integer, Unicode, UnicodeText
from sqlalchemy.orm import Mapped, mapped_column

from ..database import BaseModel


class AuditLog(BaseModel):
    """One audited request: logins, registrations, changes and evidence downloads.

    Attributes:
        user_id (int): The acting user, if known.
        username (str): The acting user's username at the time (kept if the user is renamed).
        action (str): Short action name, e.g. "login", "register", "file.download", "api.write".
        method (str): HTTP method.
        path (str): Request path.
        status_code (int): HTTP status of the response.
        ip_address (str): Client address as seen by the server.
        detail (str): Optional extra information.
    """

    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("user.id"), nullable=True, index=True)
    username: Mapped[Optional[str]] = mapped_column(UnicodeText, nullable=True, index=True)
    action: Mapped[str] = mapped_column(Unicode(64), index=True)
    method: Mapped[str] = mapped_column(Unicode(16))
    path: Mapped[str] = mapped_column(UnicodeText)
    status_code: Mapped[int] = mapped_column(Integer, index=True)
    ip_address: Mapped[Optional[str]] = mapped_column(Unicode(64), nullable=True)
    detail: Mapped[Optional[str]] = mapped_column(UnicodeText, nullable=True)
