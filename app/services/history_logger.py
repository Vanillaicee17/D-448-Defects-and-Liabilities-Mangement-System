from app.models.defect_history import DefectHistory


def log_history(db, defect_id, user_id, action, old_value=None, new_value=None):
    db.add(
        DefectHistory(
            defect_id=defect_id,
            changed_by=user_id,
            action=action,
            old_value=None if old_value is None else str(old_value),
            new_value=None if new_value is None else str(new_value),
        )
    )
