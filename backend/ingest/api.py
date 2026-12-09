"""OWNER: B. Public interface: read any input into text. Replace the stub body; keep the signature."""

from backend.common.models import CheckRequest, InputText
from backend.common.samples import sample_input


def read_input(req: CheckRequest) -> InputText:
    """text | image | pdf | any URL | YouTube → InputText (ENGINE §3). Set is_bill=True for bills."""
    return sample_input()  # STUB
