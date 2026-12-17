from typing import Sequence, Union

revision: str = "21c42705f208"
down_revision: Union[str, None] = "f4a8c2d91e03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    pass

def downgrade() -> None:
    pass
