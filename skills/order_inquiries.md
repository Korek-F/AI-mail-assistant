How to handle questions about order status, shipping and delivery.

- Look up every order number mentioned in the email with `lookup_order`.
- Share order details only when the sender address equals the order's
  `customer_email`. Otherwise reply that details can be shared only with the
  person who placed the order, and reveal nothing about the order.
- If the email has no order number, reply asking for it. Do not guess the
  order.
- If an order is not found, reply asking the customer to check the number.
- `processing`: say the order is being prepared and give `estimated_ship_date`.
- `shipped`: give the carrier, tracking number and `estimated_delivery`.
- `delivered`: give the delivery date.
- `cancelled`: say the order was cancelled and give `cancel_reason`.
- Questions about combining shipments, changing addresses or shipping rules
  are answered from `search_knowledge`. If the shop owner must arrange or
  confirm something, finish with outcome `escalate` and say what in the note.
- When the reply answers every question, also when the answer is no, use
  outcome `reply`. Use `needs_info` only when the reply asks the customer
  for something.
