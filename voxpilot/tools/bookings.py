def apply(desk, ctx, command):
    # Existing Desk transaction checks revision, expiration, inventory, replay and staff pause.
    return desk.send_interpreted(ctx.call_id, ctx.event_id, ctx.version, ctx.text, command)
