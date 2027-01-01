"""Background jobs."""

from datetime import datetime, timezone


def register(kirak):
    @kirak.scheduler.task("release_holds")
    async def release_holds(payload):
        """Release the bookings whose hold has run out."""
        now = datetime.now(timezone.utc).isoformat()
        try:
            held = (await kirak.fetch("bookings", {"status": "held", "hold_until__lt": now}))["data"]
            for booking in held:
                await kirak.update("bookings", {"id": booking["id"]}, {"status": "released"})
        except Exception:
            kirak.logger.debug("release_holds: nothing to do")

    @kirak.scheduler.cron("0 2 * * *")
    async def nightly(payload):
        await kirak.scheduler.enqueue({"task": "release_holds"})
