def handle(ctx, node, p):
    ctx.db.ack_command(p.cmd_id, p.ok)
