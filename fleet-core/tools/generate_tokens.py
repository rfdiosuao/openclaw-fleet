"""
实例Token生成工具
用于预分配实例认证Token
"""
import hashlib
import secrets
import asyncio
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
import sys

# 数据库URL（从环境变量或默认）
DATABASE_URL = "postgresql+asyncpg://fleet:fleet@localhost:5432/fleet"


async def generate_token(instance_id: str, description: str = ""):
    """生成实例Token并存储"""
    # 生成Token
    token = f"oc_{secrets.token_urlsafe(32)}"
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    # 存储到数据库
    engine = create_async_engine(DATABASE_URL)
    async_session = async_sessionmaker(engine, class_=AsyncSession)

    async with async_session() as db:
        from sqlalchemy import text
        await db.execute(
            text("""
                INSERT INTO instance_tokens (instance_id, token_hash, description)
                VALUES (:instance_id, :token_hash, :description)
                ON CONFLICT (instance_id) DO UPDATE SET token_hash = :token_hash
            """),
            {"instance_id": instance_id, "token_hash": token_hash, "description": description}
        )
        await db.commit()

    print(f"Instance ID: {instance_id}")
    print(f"Token: {token}")
    print(f"Token Hash: {token_hash}")
    print("\n请妥善保管Token，此Token用于实例认证！")

    return token


async def batch_generate(instance_ids: list):
    """批量生成Token"""
    for instance_id in instance_ids:
        await generate_token(instance_id)
        print("-" * 40)


def main():
    if len(sys.argv) < 2:
        print("Usage: python generate_tokens.py <instance_id> [description]")
        print("   or: python generate_tokens.py --batch <file_with_ids>")
        sys.exit(1)

    if sys.argv[1] == "--batch":
        # 批量模式
        file_path = sys.argv[2]
        with open(file_path) as f:
            ids = [line.strip() for line in f if line.strip()]
        asyncio.run(batch_generate(ids))
    else:
        # 单个模式
        instance_id = sys.argv[1]
        description = sys.argv[2] if len(sys.argv) > 2 else ""
        asyncio.run(generate_token(instance_id, description))


if __name__ == "__main__":
    main()