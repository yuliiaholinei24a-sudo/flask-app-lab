import click

from app import db

from . import user_bp
from .models import ROLES, User


@user_bp.cli.command("set-role")
@click.argument("email")
@click.argument("role", type=click.Choice(ROLES))
def set_role(email, role):
    """Змінити роль користувача: flask users set-role EMAIL admin|user"""
    user = db.session.scalar(db.select(User).where(User.email == email))

    if user is None:
        raise click.ClickException(f"Користувача з email {email} не знайдено.")

    user.role = role
    db.session.commit()
    click.echo(f"Роль користувача {user.username} змінено на '{role}'.")
