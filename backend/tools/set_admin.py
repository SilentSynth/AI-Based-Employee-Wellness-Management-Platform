"""Grant/revoke admin for an existing account using local database access."""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select
from app.core.database import AsyncSessionLocal, engine
from app.models.user import User


async def main(email, revoke):
    try:
        async with AsyncSessionLocal() as db:
            user = (await db.execute(select(User).where(User.email == email.strip().lower()))).scalar_one_or_none()
            if user is None:
                raise SystemExit('Account not found. Register the account first.')
            user.role = 'employee' if revoke else 'admin'
            await db.commit()
            print('Administrator access revoked.' if revoke else 'Administrator access granted. Sign in again to refresh navigation.')
    finally:
        await engine.dispose()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--email', required=True)
    parser.add_argument('--revoke', action='store_true')
    args = parser.parse_args()
    asyncio.run(main(args.email, args.revoke))
