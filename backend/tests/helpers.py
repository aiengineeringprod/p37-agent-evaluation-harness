from app.contracts import EvalRunRequest, Principal


def principal(role: str = "engineer", tenant: str = "learning-lab") -> Principal:
    return Principal(tenant_id=tenant, caller_id="engineer", role=role)


def make_request(**changes) -> EvalRunRequest:
    values = {
        "tenant_id": "learning-lab",
        "caller_id": "engineer",
        "purpose": "Unit test evaluation run",
    }
    values.update(changes)
    return EvalRunRequest(**values)
