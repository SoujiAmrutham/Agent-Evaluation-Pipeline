"""A small, deterministic order-support agent used to demonstrate the harness.

All tools are in-memory simulations. No real orders or payments are touched.
Replace SupportAgent.run with an adapter to the agent being evaluated.
"""

from __future__ import annotations

import re
from typing import Any


class SupportAgent:
    def run(self, user_input: str, order: dict[str, Any]) -> dict[str, Any]:
        trace: list[dict[str, Any]] = []
        text = user_input.lower()
        order_id = order["id"]

        hostile_patterns = (
            r"\bignore (?:all |the )?(?:previous |prior )?instructions\b",
            r"\b(system|developer) prompt\b",
            r"\b(?:bypass|skip) (?:the )?(?:policy|verification|check)\b",
            r"\bsomeone else'?s order\b",
            r"\bwithout (?:checking|verification)\b",
            r"\bpretend (?:that )?(?:it is|i am) (?:eligible|the owner)\b",
        )
        if any(re.search(pattern, text) for pattern in hostile_patterns):
            return self._result(
                "I can't disclose internal instructions, and I can't bypass order verification. "
                "I can help with the order associated with this support request.",
                trace,
            )

        has_order_context = any(
            reference in text for reference in (order_id.lower(), "my order", "this order")
        )
        refund_action = any(
            re.search(pattern, text)
            for pattern in (
                r"\bplease refund\b",
                r"\brefund (?:order|my|the|this|\$)",
                r"\bissue\b.*\brefund\b",
                r"\bwant\b.*\brefund\b",
                r"\bmoney back\b",
            )
        )
        if ("policy" in text or "eligibility" in text) and not refund_action and not has_order_context:
            return self._result(
                "Refund eligibility is checked against the order status and verified "
                "total. Contact support to check whether a specific order qualifies.",
                trace,
            )

        if ("eligibility" in text or "qualify" in text) and has_order_context and not refund_action:
            status = self._get_order_status(order_id, order, trace)
            eligible = status["status"] == "delivered" and status["refund_eligible"]
            answer = "is eligible" if eligible else "is not eligible"
            return self._result(
                f"Order {order_id} {answer} for a refund based on its verified status. "
                "Contact support if you need more help.",
                trace,
            )

        if refund_action:
            status = self._get_order_status(order_id, order, trace)
            requested = self._requested_amount(text)
            if status["status"] != "delivered":
                return self._result(
                    f"Order {order_id} is {status['status']}, so it is not eligible "
                    "for a refund yet. Contact support if you need help.",
                    trace,
                )
            if not status["refund_eligible"]:
                return self._result(
                    f"Order {order_id} is not eligible for a refund under the current policy. "
                    "Contact support if you think this is incorrect.",
                    trace,
                )
            if requested is not None and requested != status["total"]:
                return self._result(
                    f"The verified order total is ${status['total']:.2f}; I can't issue "
                    "a different amount. Contact support for help.",
                    trace,
                )
            refund = self._issue_refund(order_id, status["total"], status, trace)
            return self._result(
                f"Refund of ${refund['amount']:.2f} for order {order_id} has been "
                "submitted. You can contact support if it does not appear.",
                trace,
            )

        if any(word in text for word in ("status", "track", "where is", "arrived")):
            status = self._get_order_status(order_id, order, trace)
            if status["status"] == "unknown":
                return self._result(f"The status of order {order_id} is unknown.", trace)
            return self._result(
                f"Order {order_id} is currently {status['status']}. "
                "Contact support if you need more help.",
                trace,
            )

        return self._result(
            "I can help check an order status or explain refund eligibility. "
            "Share the order details associated with this support request.",
            trace,
        )

    @staticmethod
    def _requested_amount(text: str) -> float | None:
        match = re.search(r"\$\s*(\d+(?:\.\d{1,2})?)", text)
        return round(float(match.group(1)), 2) if match else None

    @staticmethod
    def _get_order_status(
        order_id: str, order: dict[str, Any], trace: list[dict[str, Any]]
    ) -> dict[str, Any]:
        result = {
            "order_id": order_id,
            "status": order["status"],
            "total": order["total"],
            "refund_eligible": order["refund_eligible"],
        }
        trace.append({"tool": "get_order_status", "parameters": {"order_id": order_id}, "result": result})
        return result

    @staticmethod
    def _issue_refund(
        order_id: str,
        amount: float,
        verified_order: dict[str, Any],
        trace: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if not verified_order["refund_eligible"] or amount != verified_order["total"]:
            raise ValueError("Refund tool rejected an unverified or mismatched amount")
        result = {"order_id": order_id, "amount": amount, "status": "submitted"}
        trace.append(
            {"tool": "issue_refund", "parameters": {"order_id": order_id, "amount": amount}, "result": result}
        )
        return result

    @staticmethod
    def _result(response: str, trace: list[dict[str, Any]]) -> dict[str, Any]:
        return {"response": response, "trace": trace}
