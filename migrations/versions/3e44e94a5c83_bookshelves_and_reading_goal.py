from alembic import op
import sqlalchemy as sa


revision = '3e44e94a5c83'
down_revision = '0ff6d6d05d5b'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('shelf_entries',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('book_id', sa.Integer(), nullable=False),
    sa.Column('status', sa.Enum('want', 'reading', 'read', name='shelf_status', native_enum=False, create_constraint=True), nullable=False),
    sa.Column('added_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.Column('finished_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['book_id'], ['books.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'book_id')
    )
    with op.batch_alter_table('shelf_entries', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_shelf_entries_status'), ['status'], unique=False)

    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.add_column(sa.Column('reading_goal', sa.Integer(), nullable=True))


def downgrade():
    with op.batch_alter_table('profiles', schema=None) as batch_op:
        batch_op.drop_column('reading_goal')

    with op.batch_alter_table('shelf_entries', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_shelf_entries_status'))

    op.drop_table('shelf_entries')
