"""Local buyer for the USD example. Only signatures and the public key cross the API."""
from backend.protocol.merkle import build_cart_merkle_tree
from backend.protocol.money import to_cents
from backend.protocol.receipts import (build_auth_commit_payload, build_consent_payload,
                                       generate_keypair, sign_auth_commit, sign_consent)


class Buyer:
    def __init__(self, merchant_key, cart, promise):
        self._key, self.public = generate_keypair()
        self.merchant = merchant_key
        self.promise = promise
        self.cart = [dict(idx=i, sku=x["sku"], name=x["name"],
                          unit_cents=to_cents(x["amount"], allow_zero=False), qty=x["quantity"])
                     for i, x in enumerate(cart)]
        self.root = build_cart_merkle_tree(self.cart).root_hex
        self.total = sum(i["unit_cents"] * i["qty"] for i in self.cart)
        self.ref = None

    def commit(self, order, auth):
        ref = order["paypal_order_id"]
        expected = build_auth_commit_payload(
            order_ref=ref, auth_0=auth["auth_id"], h_cart=self.root, total_cents=self.total,
            promised_ship_ts=self.promise, pk_b=self.public, pk_m=self.merchant)
        if (self.ref is not None or auth["auth_commit_payload"] != expected or
                order["merchant_pubkey"] != self.merchant or order["buyer_pubkey"] != self.public or
                order["order_id"] != auth["order_id"] or "buyer_private_key" in order):
            raise ValueError("Unexpected checkout terms or identity")
        self.ref = ref
        self.oid = order["order_id"]
        return sign_auth_commit(self._key, expected)

    def swap(self, challenge, *, item, auth, sku, name, cents):
        c = challenge
        line = self.cart[item]
        if (not self.ref or c["order_ref"] != self.ref or c["order_id"] != self.oid or
                c["auth_id"] != auth or c["item_idx"] != item or c["item_sku"] != line["sku"] or
                c["item_name"] != line["name"] or c["held_cents"] != line["unit_cents"] * line["qty"] or
                c["swap_catalog"].get(sku) != {"name": name, "cents": cents} or
                type(cents) is not int or not 0 < cents <= c["held_cents"]):
            raise ValueError("Unexpected order, item or replacement terms")
        displayed = f"""Buyer consented to swap '{line["name"]}' for '{name}' at ${cents / 100:.2f}."""
        fields = {k: c[k] for k in ("seq", "prev_hash", "order_ref", "item_idx", "delay_round",
                                     "auth_id", "reauth_hash", "notice_hash")}
        payload = build_consent_payload(**fields, choice="SWAP", swapped_sku=sku,
            swapped_cents=cents, displayed_text=displayed, locale="en", ts_utc=c["timestamp_utc"])
        return dict(order_id=self.oid, choice="SWAP", swapped_sku=sku, locale="en",
                    capability_token=c["capability_token"], buyer_signature=sign_consent(self._key, payload),
                    timestamp_utc=c["timestamp_utc"])
