# Copyright 2024 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
import os
import uuid
from datetime import timedelta
from typing import Optional, Tuple

import typer
from argon2 import PasswordHasher
from rich import print
from rich.prompt import Prompt
from rich.table import Table
from sqlalchemy import not_

from api.v1 import schemas
from auth.common import create_jwt_token, validate_jwt_token
from config import get_config
from datastores.sql import database
from datastores.sql.crud.group import (
    create_group_in_db,
    get_group_by_name_from_db,
    get_groups_from_db,
)
from datastores.sql.crud.group import remove_users_from_group as remove_users_from_group_db
from datastores.sql.crud.user import (
    create_user_api_key_in_db,
    create_user_in_db,
    get_user_by_username_from_db,
    get_users_from_db,
)
from datastores.sql.crud.workflow import (
    delete_workflow_template_from_db,
    get_workflow_templates_from_db,
)
from datastores.sql.models.file import File
from datastores.sql.models.folder import Folder

# Import models to make the ORM register correctly.
from datastores.sql.models.role import Role
from datastores.sql.models.user import UserRole
from lib import retention as retention_lib

password_hasher = PasswordHasher()

app = typer.Typer(context_settings={"help_option_names": ["-h", "--help"]}, add_completion=False)


def get_username_and_password(
    username: Optional[str] = None, password: Optional[str] = None, nopassword: bool = False
) -> Tuple[str, str]:
    """
    Prompts the user for username and password, pre-filling if provided.

    Args:
        username: Optional pre-filled username. If None, prompts the user.
        password: Optional pre-filled password. If None, prompts the user.

    Returns:
        A tuple containing the username and password.

    Raises:
        typer.Exit: If either username or password is not provided after prompting.
    """

    if username:
        print("[bold blue]Username: [/]", username)
    else:
        username = Prompt.ask("[bold blue]Enter username[/]")

    if not password and not nopassword:
        password = Prompt.ask("[bold blue]Enter password[/]", password=True)

    if not username or (not password and not nopassword):
        print("[bold red]Error: Both username and password are required.[/bold red]")
        raise typer.Exit(code=1)
    return username, password


def parse_retention_time(retention: str) -> timedelta:
    """
    Parses a retention time string (<number>[m|h|D|W|M|Y], e.g. '10D') into a timedelta.

    Raises:
        typer.BadParameter: If the retention time format or unit is invalid.
    """
    try:
        return retention_lib.parse_retention(retention)
    except ValueError as e:
        raise typer.BadParameter(str(e))


def _format_size(size_bytes) -> str:
    """Formats a size in bytes into a human-readable string (e.g. 1.50 MB)."""
    if not size_bytes:
        return "0 bytes"
    units = ["bytes", "KB", "MB", "GB", "TB", "PB"]
    i = 0
    size_bytes = float(size_bytes)
    while size_bytes >= 1024 and i < len(units) - 1:
        size_bytes /= 1024
        i += 1
    return f"{size_bytes:.2f} {units[i]}"


@app.command()
def create_user(
    username: Optional[str] = typer.Argument(None, help="Username for the new user."),
    password: Optional[str] = typer.Option(
        None, "--password", "-p", help="Password for the new user."
    ),
    nopassword: bool = typer.Option(
        False, "--nopassword", "-np", help="Create user without password set."
    ),
    email: Optional[str] = typer.Option(
        None, "--email", "-e", help="Email address for the new user."
    ),
    auth: Optional[str] = typer.Option(
        "local", "--authmethod", "-m", help="Authentication method for the new user."
    ),
    admin: bool = typer.Option(False, "--admin", "-a", help="Make the user an admin."),
    role: str = typer.Option(
        "analyst", "--role", "-r", help="Platform role: admin, lead, analyst, auditor or viewer."
    ),
) -> None:
    """
    Creates a new user in the system.

    Prompts for username and password if not provided as arguments.

    Args:
        username: Username for the new user. Prompts if None.
        password: Password for the new user. Prompts if None.
        admin: If True, creates the user with admin privileges.

    Raises:
        typer.Exit: If the user already exists or if username/password are not provided.
    """
    with database.SessionLocal() as db:
        # Check for existing user *before* potentially prompting
        if username and get_user_by_username_from_db(db, username):
            print("[bold red]Error: User already exists.[/bold red]")
            raise typer.Exit(code=1)

        # Get username and password, prompting if necessary
        if not username or not password:
            username, password = get_username_and_password(username, password, nopassword)

        # Create the new user
        hashed_password = password_hasher.hash(password) if not nopassword else None
        password_hash_algorithm = "argon2id" if not nopassword else None
        new_user = schemas.UserCreate(
            display_name=username,
            username=username,
            email=email,
            password_hash=hashed_password,
            password_hash_algorithm=password_hash_algorithm,
            auth_method=auth,
            uuid=uuid.uuid4(),
            is_admin=admin or role == "admin",
            role="admin" if admin else role,
        )
        create_user_in_db(db, new_user)
        if nopassword:
            print(f"User with username '{username}' created without a password.")
        else:
            print(f"User with username '{username}' created and password set.")


@app.command()
def change_password(
    username: Optional[str] = typer.Argument(None, help="Username of the user."),
    new_password: Optional[str] = typer.Option(
        None, "--password", "-p", help="New password for the user."
    ),
) -> None:
    """
    Changes the password of an existing local user.

    Prompts for username and new password if not provided as arguments.

    Args:
        username: Username of the user whose password will be changed. Prompts if None.
        new_password: The new password for the user. Prompts if None.

    Raises:
        typer.Exit: If the user does not exist, is not a local user,
                    or if username/new_password are not provided.
    """
    existing_user = None

    with database.SessionLocal() as db:
        # Check for existing user *before* potentially prompting
        if username:
            existing_user = get_user_by_username_from_db(db, username)
            if not existing_user:
                print("[bold red]Error: User does not exist.[/bold red]")
                raise typer.Exit(code=1)
            if existing_user.auth_method != "local":
                print("[bold red]Error: You can only change password for local users.[/bold red]")
                raise typer.Exit(code=1)

        # Get username and password, prompting if necessary
        if not username or not new_password:
            username, new_password = get_username_and_password(username, new_password)

        if not existing_user:
            existing_user = get_user_by_username_from_db(db, username)

        existing_user.password_hash = password_hasher.hash(new_password)
        db.add(existing_user)
        db.commit()
        print(f"Password updated for user '{username}'.")


@app.command()
def create_api_key(
    username: str = typer.Argument(None, help="User to create API key for."),
    key_name: str = typer.Option(..., "--key-name", "-n", help="Name for the API key."),
    key_description: Optional[str] = typer.Option(
        None, "--description", "-d", help="Description for the API key (optional)."
    ),
) -> None:
    """
    Creates a new API key (refresh token) for a specified user.

    The generated API key (refresh token) is printed to the console.

    Args:
        username: Username of the user for whom to create the API key. Prompts if None.
        key_name: A descriptive name for the API key.
        key_description: An optional description for the API key.

    Raises:
        typer.Exit: If the user is not found.
    """
    with database.SessionLocal() as db:
        # If username is not provided, prompt for it
        if not username:
            username = Prompt.ask("[bold blue]Enter username[/]")

        user = get_user_by_username_from_db(db, username)
        if not user:
            print(f"[bold red]Error: User with username '{username}' not found.[/bold red]")
            raise typer.Exit(code=1)

        current_config = get_config()
        TOKEN_EXPIRE_MINUTES = current_config["auth"]["jwt_header_default_refresh_expire_minutes"]
        refresh_token = create_jwt_token(
            audience="api-client",
            expire_minutes=TOKEN_EXPIRE_MINUTES,
            subject=user.uuid.hex,
            token_type="refresh",
        )
        payload = validate_jwt_token(
            refresh_token,
            expected_token_type="refresh",
            expected_audience="api-client",
        )
        new_api_key = schemas.UserApiKeyCreate(
            display_name=key_name,
            description=key_description or "",
            token_jti=payload["jti"],
            token_exp=payload["exp"],
            user_id=user.id,
        )
        create_user_api_key_in_db(db, new_api_key)

        print(refresh_token)


@app.command()
def set_admin(
    username: Optional[str] = typer.Argument(None, help="Username of the user."),
    admin: bool = typer.Option(
        True, "--admin/--no-admin", "-a/-na", help="Set admin status of the user."
    ),
) -> None:
    """
    Sets or removes administrator privileges for a specified user.

    Prompts for username if not provided as an argument.

    Args:
        username: Username of the user whose admin status will be changed. Prompts if None.
        admin: Boolean flag to set (True) or remove (False) admin privileges.

    Raises:
        typer.Exit: If the user is not found.
    """
    if not username:
        username = Prompt.ask("[bold blue]Enter username[/]")

    with database.SessionLocal() as db:
        existing_user = get_user_by_username_from_db(db, username)
        if not existing_user:
            print(f"[bold red]Error: User with username '{username}' not found.[/bold red]")
            raise typer.Exit(code=1)

        existing_user.is_admin = admin
        if admin:
            existing_user.role = "admin"
        elif existing_user.role == "admin":
            existing_user.role = "analyst"
        db.add(existing_user)
        db.commit()

        if admin:
            print(f"'{username}' is now an admin.")
        else:
            print(f"Admin privileges removed for '{username}'.")


@app.command()
def user_details(
    username: str = typer.Argument(..., help="Username of the user."),
) -> None:
    """
    Displays detailed information about a specific user in a table format.

    Args:
        username: Username of the user to display details for.

    Raises:
        typer.Exit: If the user is not found.
    """
    with database.SessionLocal() as db:
        existing_user = get_user_by_username_from_db(db, username)
        if not existing_user:
            print(f"[bold red]Error: User with username '{username}' not found.[/bold red]")
            raise typer.Exit(code=1)

        table = Table(title=f"User Details: {username}")
        table.add_column("Attribute", style="cyan", width=12)
        table.add_column("Value", style="magenta")
        table.add_row("UUID", str(existing_user.uuid))
        table.add_row("Display Name", existing_user.display_name)
        table.add_row("Username", existing_user.username)
        table.add_row("Auth Method", existing_user.auth_method)
        table.add_row("Is Admin", str(existing_user.is_admin))

        print(table)


@app.command()
def list_users() -> None:
    """Displays a list of all users in a table."""
    with database.SessionLocal() as db:
        users = get_users_from_db(db)

        table = Table(title="List of Users")
        table.add_column("Username", style="green")
        table.add_column("Display Name", style="magenta")
        table.add_column("UUID", style="cyan")
        table.add_column("Is Admin", style="yellow")
        table.add_column("Is Active", style="yellow")
        table.add_column("Is Robot", style="yellow")
        table.add_column("Created", style="steel_blue")

        for user in users:
            table.add_row(
                user.username,
                user.display_name,
                str(user.uuid),
                str(user.is_admin),
                str(user.is_active),
                str(user.is_robot),
                str(user.created_at),
            )

        print(table)


@app.command()
def fix_ownership() -> None:
    """Fixes ownership by adding missing OWNER roles to Files and Folders."""
    with database.SessionLocal() as db:
        # Query for Files and Folders without an OWNER UserRole
        files_without_owner = (
            db.query(File)
            .filter(
                not_(
                    File.user_roles.any(
                        UserRole.role == Role.OWNER
                    )  # Check if any UserRole has Role.OWNER
                )
            )
            .all()
        )

        folders_without_owner = (
            db.query(Folder)
            .filter(
                not_(
                    Folder.user_roles.any(
                        UserRole.role == Role.OWNER
                    )  # Check if any UserRole has Role.OWNER
                )
            )
            .all()
        )

        # Add OWNER UserRole to the queried Files and Folders
        for file_obj in files_without_owner:
            owner_role = UserRole(user=file_obj.user, role=Role.OWNER)
            db.add(owner_role)
            file_obj.user_roles.append(owner_role)

        for folder_obj in folders_without_owner:
            owner_role = UserRole(user=folder_obj.user, role=Role.OWNER)
            db.add(owner_role)
            folder_obj.user_roles.append(owner_role)

        # Commit the changes to the database
        db.commit()

        print(
            f"Added missing OWNER roles to {len(files_without_owner)} files and {len(folders_without_owner)} folders."
        )


@app.command()
def list_workflow_templates() -> None:
    """Lists all workflow templates in a table."""
    with database.SessionLocal() as db:
        templates = get_workflow_templates_from_db(db)

        table = Table(title="List of Workflow Templates")
        table.add_column("Workflow template ID", style="cyan")
        table.add_column("Display Name", style="green")
        table.add_column("Description", style="magenta")
        table.add_column("spec_json", style="cyan")
        table.add_column("username", style="green")

        for template in templates:
            table.add_row(
                str(template.id),
                template.display_name,
                template.description,
                template.spec_json,
                template.user.username,
            )

        print(table)


@app.command()
def purge_deleted_files(
    force: bool = typer.Option(False, "--force", "-f", help="Purge files without asking."),
    retention: Optional[str] = typer.Option(
        None,
        "--older-than",
        help="Purge files older than this duration (e.g., '10D', '2W', '1M', '6h').",
    ),
    batch_size: int = typer.Option(
        1000, "--batch-size", "-b", help="Number of files to process per batch."
    ),
) -> None:
    """
    Permanently deletes files marked as deleted from the filesystem and updates the database.

    Files are processed in batches. The command provides a summary and requires
    confirmation unless '--force' is used. Files can be filtered by retention time.
    Files that reference a read-only storage provider are only marked purged; the
    original evidence is never touched. Same code as POST /api/v1/maintenance/purge-deleted-files.
    """
    db = database.SessionLocal()
    try:
        try:
            summary = retention_lib.purge_deleted_files(db, retention, dry_run=True)
        except ValueError as e:
            print(f"[bold red]Error:[/bold red] {e}")
            return
        if summary.cutoff:
            print(f"Applying retention filter: Purging files deleted on or before {summary.cutoff}")
        if not summary.matched_files:
            print("[bold green]No files matching criteria are waiting for purging.[/bold green]")
            return

        print("[bold blue]Purge request summary:[/bold blue]")
        print(f"  Number of files to purge: [bold]{summary.matched_files}[/bold]")
        print(f"  Total size: [bold]{_format_size(summary.matched_bytes)}[/bold]")

        if not force and not typer.confirm(
            f"Are you sure you want to permanently delete {summary.matched_files} files from the filesystem and database?"
        ):
            print("[bold red]Purge cancelled.[/bold red]")
            return

        print(f"[bold yellow]Starting purge process in batches of {batch_size}...[/bold yellow]")
        result = retention_lib.purge_deleted_files(
            db, retention, dry_run=False, batch_size=batch_size, progress=lambda m: print(f"  {m}")
        )
        for error in result.errors:
            print(f"[bold red]{error}[/bold red]")
        print(
            f"[bold green]Successfully[/bold green] purged {result.purged_files} files "
            f"({_format_size(result.freed_bytes)} freed)"
        )
        if result.references_kept:
            print(f"  {result.references_kept} references to evidence kept in place marked purged; originals untouched.")
        if result.errors:
            print(
                f"[bold yellow]Note: {len(result.errors)} files encountered errors during filesystem removal.[/bold yellow]"
            )
    except Exception as outer_e:
        print(f"[bold red]An unexpected error occurred during the purge process: {outer_e}[/bold red]")
        db.rollback()
    finally:
        db.close()

@app.command()
def delete_workflow_template(
    template_id: int = typer.Argument(help="The workflow template ID to delete."),
) -> None:
    """
    Deletes a specific workflow template from the database.

    Args:
        template_id: The ID of the workflow template to delete.
                     An error message is printed if the template is not found.
    """
    with database.SessionLocal() as db:
        try:
            delete_workflow_template_from_db(db, template_id)
            print(f"Workflow template with ID {template_id} has been deleted.")
        except ValueError as e:
            print(f"Error: {e}")


@app.command()
def list_groups():
    """Lists all groups in a table."""
    with database.SessionLocal() as db:
        groups = get_groups_from_db(db)
        table = Table(title="List of Groups")
        table.add_column("Group Name", style="green")
        table.add_column("Description", style="magenta")
        table.add_column("Number of users", style="yellow")
        table.add_column("Created")
        for group in groups:
            table.add_row(
                group.name,
                group.description,
                str(len(group.users)),
                str(group.created_at),
            )
        print(table)


@app.command()
def create_group(
    group_name: str = typer.Argument(..., help="Name of the group to create."),
    description: str = typer.Option("", "--description", "-d", help="Description of the group."),
):
    """
    Creates a new user group.

    Args:
        group_name: The name for the new group. Must be unique.
        description: An optional description for the group.

    Raises:
        typer.Exit: If a group with the same name already exists.
    """
    with database.SessionLocal() as db:
        group = get_group_by_name_from_db(db, group_name)
        if group:
            print(f"Group '{group_name}' already exists.")
            raise typer.Exit(code=1)
        new_group = schemas.GroupCreate(name=group_name, description=description)
        create_group_in_db(db, new_group)
        print(f"Group '{group_name}' created")


@app.command()
def rename_group(
    old_group_name: str = typer.Argument(..., help="Old name of the group."),
    new_group_name: str = typer.Argument(..., help="New name of the group."),
):
    """
    Renames an existing user group.

    Args:
        old_group_name: The current name of the group to be renamed.
        new_group_name: The new name for the group.

    Raises:
        typer.Exit: If the group with the old name is not found.
    """
    with database.SessionLocal() as db:
        group = get_group_by_name_from_db(db, old_group_name)
        if not group:
            print(f"Group '{old_group_name}' not found.")
            raise typer.Exit(code=1)

        group.name = new_group_name
        db.commit()
        print(f"Group '{old_group_name}' renamed to '{new_group_name}'.")


@app.command()
def add_users_to_group(
    group_name: str = typer.Argument(..., help="Name of the group."),
    usernames: str = typer.Argument(..., help="List of usernames to add to the group."),
):
    """
    Adds a list of users (specified by usernames) to a specified group.

    Usernames should be provided as a comma-separated string.

    Args:
        group_name: The name of the group to add users to.
        usernames: A comma-separated string of usernames to add to the group.

    Raises:
        typer.Exit: If the specified group is not found.
                    Prints messages for users not found or already in the group.
    """
    with database.SessionLocal() as db:
        group = get_group_by_name_from_db(db, group_name)
        if not group:
            print(f"Group '{group_name}' not found.")
            raise typer.Exit(code=1)

        for username in usernames.split(","):
            user = get_user_by_username_from_db(db, username)
            if not user:
                print(f"User '{username}' not found.")
                continue

            if user in group.users:
                print(f"User '{username}' is already in group '{group_name}'.")
                continue

            group.users.append(user)
            print(f"User '{username}' added to group '{group_name}'.")

        db.commit()


@app.command()
def remove_users_from_group(
    group_name: str = typer.Argument(..., help="Name of the group."),
    usernames: str = typer.Argument(
        ..., help="Comma-separated list of usernames to remove from the group."
    ),
):
    """
    Removes one or more users from a specified group.

    This command will attempt to remove each user listed in the comma-separated
    `usernames` argument from the group identified by `group_name`.
    It will print warnings for users not found or users not currently in the group.

    Args:
        group_name: The name of the group from which users will be removed.
        usernames: A comma-separated string of usernames to remove from the group.
    """
    with database.SessionLocal() as db:
        group = get_group_by_name_from_db(db, group_name)
        if not group:
            print(f"[bold red]Error: Group '{group_name}' not found.[/bold red]")
            raise typer.Exit(code=1)

        usernames_to_remove = [uname.strip() for uname in usernames.split(",")]
        actual_usernames_removed = []

        for username in usernames_to_remove:
            user = get_user_by_username_from_db(db, username)
            if not user:
                print(f"Warning: User '{username}' not found. Skipping.")
                continue

            if user not in group.users:
                print(f"Info: User '{username}' is not in group '{group_name}'. Skipping.")
                continue
            actual_usernames_removed.append(username)

        remove_users_from_group_db(db, group, actual_usernames_removed)
        print(f"Attempted to remove users from group '{group_name}'.")


@app.command()
def list_group_members(
    group_name: str = typer.Argument(..., help="Name of the group."),
):
    """
    Lists all members of a specific group in a formatted table.

    Args:
        group_name: The name of the group whose members are to be listed.
    """
    with database.SessionLocal() as db:
        group = get_group_by_name_from_db(db, group_name)
        if not group:
            print(f"[bold red]Error: Group '{group_name}' not found.[/bold red]")
            raise typer.Exit(code=1)

        if not group.users:
            print(f"Group '{group_name}' has no members.")
            raise typer.Exit()

        table = Table(title=f"Members of Group: {group_name}")
        table.add_column("Username", style="green")
        table.add_column("Display Name", style="magenta")
        table.add_column("UUID", style="cyan")

        for user in group.users:
            table.add_row(
                user.username,
                user.display_name,
                str(user.uuid),
            )
        print(table)


@app.command()
def soft_delete_empty_folders(
    force: bool = typer.Option(False, "--force", "-f", help="Soft delete folders without asking."),
    retention: Optional[str] = typer.Option(
        None,
        "--older-than",
        help="Soft delete folders older than this duration (e.g., '10D', '2W', '1M').",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Show which folders would be removed without actually removing them.",
    ),
) -> None:
    """
    Soft deletes (mark deleted) empty folders from the database that are older than a
    specified retention time.

    An empty folder is defined as a Folder record that has no associated File
    records, no workflows and no subfolders. Same code as
    POST /api/v1/maintenance/soft-delete-empty-folders.
    """
    with database.SessionLocal() as db:
        try:
            try:
                preview = retention_lib.soft_delete_empty_folders(db, retention, dry_run=True)
            except ValueError as e:
                print(f"[bold red]Error:[/bold red] {e}")
                return
            if preview["cutoff"]:
                print(
                    f"Applying retention filter: Marking empty folders as deleted created before {preview['cutoff']}"
                )
            if not preview["count"]:
                print("[bold green]No empty folders older than the specified time found.[/bold green]")
                return

            print(f"[bold blue]Empty folders to soft delete:[/bold blue] [bold]{preview['count']}[/bold]")
            if dry_run:
                print(
                    "[bold yellow]Dry run mode enabled. The following folders would be removed:[/bold yellow]"
                )
                table = Table(title="Folders to be marked as deleted (Dry Run)")
                table.add_column("Folder ID", style="cyan")
                table.add_column("Folder Name", style="green")
                table.add_column("Created At", style="green")
                for folder in preview["folders"]:
                    table.add_row(str(folder["id"]), str(folder["display_name"]), str(folder["created_at"]))
                print(table)
                return

            if not force and not typer.confirm(
                f"Are you sure you want to soft delete {preview['count']} empty folders?"
            ):
                print("[bold red]Deletion cancelled.[/bold red]")
                return

            result = retention_lib.soft_delete_empty_folders(db, retention, dry_run=False)
            print(
                f"[bold green]Successfully marked {result['count']} empty folders as deleted.[/bold green]"
            )
        except Exception as e:
            print(f"[bold red]An unexpected error occurred during folder deletion: {e}[/bold red]")
            db.rollback()

@app.command()
def set_role(
    username: str = typer.Argument(..., help="Username of the user."),
    role: str = typer.Argument(..., help="admin, lead, analyst, auditor or viewer."),
    activate: bool = typer.Option(False, "--activate", help="Also approve (activate) the account."),
) -> None:
    """Sets a user's TetraTrace platform role (and optionally approves the account)."""
    from lib import platform_roles

    if role not in platform_roles.PLATFORM_ROLES:
        print(f"[bold red]Error: unknown role '{role}'. Roles: {', '.join(platform_roles.PLATFORM_ROLES)}[/bold red]")
        raise typer.Exit(code=1)
    with database.SessionLocal() as db:
        user = get_user_by_username_from_db(db, username)
        if not user:
            print(f"[bold red]Error: User with username '{username}' not found.[/bold red]")
            raise typer.Exit(code=1)
        user.role = role
        user.is_admin = role == platform_roles.ADMIN
        if activate:
            user.is_active = True
        db.add(user)
        db.commit()
        print(f"'{username}' is now {role}" + (" and active." if activate else "."))


@app.command()
def seed_templates(
    owner: str = typer.Option("admin", "--owner", help="User that owns the templates."),
) -> None:
    """Creates TetraTrace's ready-made workflow templates for the workers that are running.

    Safe to run again: existing templates are kept, and templates whose workers were
    not running last time (e.g. the --extras workers) are added now.
    """
    from celery.app import Celery

    from datastores.sql.models.workflow import WorkflowTemplate
    from lib import celery_utils, tetratrace_templates

    redis_url = os.getenv("REDIS_URL")
    registered = celery_utils.get_registered_tasks(Celery(broker=redis_url, backend=redis_url))
    with database.SessionLocal() as db:
        user = get_user_by_username_from_db(db, owner)
        if not user:
            print(f"[bold red]Error: User '{owner}' not found.[/bold red]")
            raise typer.Exit(code=1)
        existing = {
            t.display_name
            for t in db.query(WorkflowTemplate).filter(WorkflowTemplate.is_deleted.is_(False))
        }
        created = 0
        for template, spec_json, reason in tetratrace_templates.seed(existing, registered):
            if spec_json:
                db.add(
                    WorkflowTemplate(
                        display_name=template.name,
                        description=template.description,
                        spec_json=spec_json,
                        user_id=user.id,
                    )
                )
                db.commit()
                created += 1
            print(f"{template.name}: {reason}")
        print(f"{created} template(s) created.")


if __name__ == "__main__":
    app()
