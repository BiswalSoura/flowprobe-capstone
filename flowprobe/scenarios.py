from dataclasses import dataclass
from urllib.parse import urlencode

from .domain import Goal, Step


GOALS = {
    "draft": Goal("Reopen an order draft and verify the saved reference", {
        "orders": Step("new create add order", "click"),
        "draft-editor": Step("reference customer order", "fill", "DEMO-742"),
        "draft-editor#filled": Step("save keep draft", "click"),
        "draft-saved": Step("reopen view open draft", "click"),
    }, "draft-detail", {"reference": "DEMO-742", "status": "Draft"}),
    "hold": Goal("Place an order on hold and verify the displayed reason", {
        "orders": Step("open view existing order", "click"),
        "order-detail": Step("hold pause suspend order", "click"),
        "hold-editor": Step("reason note hold", "fill", "Awaiting approval"),
        "hold-editor#filled": Step("confirm apply activate hold", "click"),
    }, "hold-detail", {"reason": "Awaiting approval", "status": "On hold"}),
    "quantity": Goal("Save a quantity change and verify the order total", {
        "orders": Step("open view existing order", "click"),
        "order-detail": Step("adjust edit change quantity", "click"),
        "quantity-editor": Step("quantity units count", "fill", "3"),
        "quantity-editor#filled": Step("save apply update quantity", "click"),
    }, "quantity-detail", {"quantity": "3", "total": "75.00"}),
    "validation": Goal("Submit an incomplete order and verify required-field feedback", {
        "orders": Step("new create add order", "click"),
        "draft-editor": Step("submit send place order", "click"),
    }, "validation-detail", {"message": "Enter a customer reference.", "status": "Unsaved"}),
}

# Labels for supervised demonstrations only. They are excluded from observations and features.
EXPERT = {
    "draft": ("new", "reference", "saveDraft", "reopen"),
    "hold": ("existing", "hold", "reason", "confirmHold"),
    "quantity": ("existing", "adjust", "quantity", "saveQuantity"),
    "validation": ("new", "submit"),
}


@dataclass(frozen=True)
class Case:
    workflow: str
    family: int
    variant: int = 0
    faulty: bool = False

    @property
    def id(self) -> str:
        outcome = "regression" if self.faulty else "clean"
        return f"{self.workflow}-f{self.family}-v{self.variant}-{outcome}"

    @property
    def path(self) -> str:
        return "/?" + urlencode({"workflow": self.workflow, "family": self.family,
                                 "variant": self.variant, "faulty": int(self.faulty)})


SPLITS = {"train": (0, 1, 2, 3), "validation": (4,), "test": (5, 6)}
