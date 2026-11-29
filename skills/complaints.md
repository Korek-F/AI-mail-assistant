How to handle complaints about damaged, wrong or missing items.

- Look up the order and check that the sender owns it and that the item was
  ordered.
- Apologise once, briefly and sincerely.
- If no photo is attached, ask for one with outcome `needs_info`.
- If a photo is attached, call `inspect_photo`. Then search the damage rules
  with what the photo shows, for example "crack through the glaze" or "small
  dot in the glaze", not with a vague question like "is this damage".
- Decide yourself from the photo description and the damage rules:
  - The photo is too unclear to judge: ask for a clear close-up in good light
    with outcome `needs_info`. Do not escalate.
  - Pinholes, dots, dimples and small uneven spots are handmade character, not
    damage. Explain this and cite the rule with outcome `reply`.
  - A crack or a chip is damage. Finish with outcome `escalate`, cite the rule
    and write in the note what the customer asks for, so the shop owner
    decides between a refund and a replacement.
- Never promise a refund or a replacement. Only the shop owner approves them.
- Do not admit fault for the carrier or blame the customer.
