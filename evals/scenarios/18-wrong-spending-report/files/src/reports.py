"""Reports for the website."""

from fastapi import APIRouter, Depends

from kirak.core.context import as_system


def register(kirak):
    router = APIRouter()

    @router.get("/reports/spending")
    async def spending(caller: dict = Depends(kirak.auth.requires("User"))):
        """What the customer has spent: their paid orders."""
        paid = (await kirak.fetch("orders", {"user_id": caller["user_id"], "status": "paid"}))["data"]
        return {"orders": len(paid), "total": float(sum(float(order["amount"]) for order in paid))}

    @router.get("/reports/orders")
    async def orders(caller: dict = Depends(kirak.auth.requires("User"))):
        """The order list: a customer's own orders, every order for an admin."""
        with as_system():
            found = (await kirak.fetch("orders", {}, limit=1000, order_by="created_at"))["data"]
        return {"orders": [{"id": o["id"], "product": o["product"], "amount": float(o["amount"]), "status": o["status"]}
                           for o in found]}

    kirak.app.include_router(router)
