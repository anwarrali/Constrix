from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import HTTPException

PERMISSION_DENIED = "PERMISSION_DENIED"
NOT_FOUND = "NOT_FOUND"
RECIPIENT_REQUIRED = "RECIPIENT_REQUIRED"
RECIPIENT_NOT_ALLOWED = "RECIPIENT_NOT_ALLOWED"
VALIDATION_ERROR = "VALIDATION_ERROR"
WORKFLOW_CONFLICT = "WORKFLOW_CONFLICT"
STALE_TARGET = "STALE_TARGET"
EVIDENCE_REQUIRED = "EVIDENCE_REQUIRED"
CLARIFICATION_REQUIRED = "CLARIFICATION_REQUIRED"
SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
ACTION_FAILED = "ACTION_FAILED"
TARGET_TASK_REQUIRED = "TARGET_TASK_REQUIRED"
TARGET_TASK_NOT_FOUND = "TARGET_TASK_NOT_FOUND"
TARGET_ISSUE_REQUIRED = "TARGET_ISSUE_REQUIRED"
ASSIGNEE_REQUIRED = "ASSIGNEE_REQUIRED"
ASSIGNEE_NOT_ELIGIBLE = "ASSIGNEE_NOT_ELIGIBLE"
DATE_REQUIRED = "DATE_REQUIRED"
NO_CHANGE_REQUESTED = "NO_CHANGE_REQUESTED"
NEEDS_REVIEW_BEFORE_EXECUTION = "NEEDS_REVIEW_BEFORE_EXECUTION"
TASK_NOT_STARTABLE = "TASK_NOT_STARTABLE"
PROGRESS_LOCKED = "PROGRESS_LOCKED"
PROGRESS_DECREASE_UNCONFIRMED = "PROGRESS_DECREASE_UNCONFIRMED"
PROGRESS_OUT_OF_RANGE = "PROGRESS_OUT_OF_RANGE"
REVIEW_NOT_REQUIRED = "REVIEW_NOT_REQUIRED"
REVIEW_NOT_COMPLETE = "REVIEW_NOT_COMPLETE"
DELETION_NOT_CONFIRMED = "DELETION_NOT_CONFIRMED"


@dataclass(frozen=True)
class ActionFailure:
    error_code: str
    text_ar: str
    text_en: str
    detail: str = ""
    status_code: int | None = None
    details: dict = field(default_factory=dict)

    def text_for(self, language: str | None) -> str:
        return self.text_ar if str(language or "").startswith("ar") else self.text_en

    def as_dict(self, language: str | None = None) -> dict:
        return {
            "errorCode": self.error_code,
            "userMessage": self.text_for(language),
            "userMessageAr": self.text_ar,
            "userMessageEn": self.text_en,
            "details": self.details,
        }


_MESSAGES: dict[str, tuple[str, str]] = {
    PERMISSION_DENIED: (
        "ما عندك صلاحية تعمل هذا التعديل.",
        "You do not have permission to make this change.",
    ),
    NOT_FOUND: (
        "ما لقيت الشي اللي بدك تعدله. يمكن يكون انحذف أو تغيّر.",
        "I could not find what you wanted to change — it may have been removed.",
    ),
    RECIPIENT_REQUIRED: (
        "لمين بدك أبعت الرسالة؟",
        "Who should I send it to?",
    ),
    RECIPIENT_NOT_ALLOWED: (
        "ما بقدر أبعت لهذا الشخص من هذا المشروع.",
        "I cannot send to that person from this project.",
    ),
    VALIDATION_ERROR: (
        "في معلومة ناقصة أو مش مظبوطة قبل ما أقدر أنفذها.",
        "Something is missing or does not fit before I can do that.",
    ),
    WORKFLOW_CONFLICT: (
        "ما بقدر أعمل هذا حسب وضع المهمة الحالي.",
        "That does not fit the current state of this work.",
    ),
    STALE_TARGET: (
        "تغيّر الوضع من وقت ما راجعناه. راجعه مرة كمان وأكّده.",
        "This changed since you reviewed it. Have another look and confirm again.",
    ),
    EVIDENCE_REQUIRED: (
        "لازم صور قبل ما أقدر أسجل هذا التحديث.",
        "Photos are required before I can record this update.",
    ),
    CLARIFICATION_REQUIRED: (
        "لسه في معلومة ناقصة قبل ما أنفذها.",
        "Something is still missing before I can do that.",
    ),
    SERVICE_UNAVAILABLE: (
        "ما قدرت أنفذ الطلب حاليًا لأن الخدمة مش متاحة. جرّب مرة ثانية.",
        "I could not do that right now — the service is unavailable. Try again.",
    ),
    ACTION_FAILED: (
        "ما قدرت أنفذ الطلب. ما تغيّر إشي بالمشروع.",
        "I could not do that. Nothing in the project was changed.",
    ),
    TARGET_TASK_REQUIRED: (
        "ما عرفت أي مهمة تقصد، فما نفذت إشي. احكيلي اسم المهمة أو رقمها وبعملها.",
        "I did not know which task you meant, so I changed nothing. "
        "Tell me the task name or its number and I will do it.",
    ),
    TARGET_TASK_NOT_FOUND: (
        "المهمة مش موجودة — يمكن تكون انحذفت أو انتقلت لمشروع تاني.",
        "That task no longer exists — it may have been deleted or moved.",
    ),
    TARGET_ISSUE_REQUIRED: (
        "ما عرفت أي مشكلة تقصد، فما غيّرت إشي. احكيلي أي وحدة فيهم.",
        "I did not know which issue you meant, so I changed nothing. "
        "Tell me which one.",
    ),
    ASSIGNEE_REQUIRED: (
        "ما قدرت أعيّن المهمة لأني ما حددت الشخص. مين بدك يكون مسؤول عنها؟",
        "I could not assign the task because I do not know who to assign it "
        "to. Who should be responsible for it?",
    ),
    ASSIGNEE_NOT_ELIGIBLE: (
        "ما بقدر أعيّن المهمة لهذا الشخص. المهام بتنعطى لأعضاء المشروع "
        "النشطين فقط.",
        "I cannot assign the task to that person. Tasks go to active members "
        "of this project.",
    ),
    DATE_REQUIRED: (
        "المهمة جاهزة للتحديث، بس التاريخ المطلوب مش واضح. لأي يوم بدك تخليه؟",
        "The task is ready to update, but the date you want is not clear. "
        "What day should it be?",
    ),
    NO_CHANGE_REQUESTED: (
        "ما لقيت إشي جديد أغيّره، فما عدّلت إشي.",
        "I could not find anything new to change, so I changed nothing.",
    ),
    NEEDS_REVIEW_BEFORE_EXECUTION: (
        "ما كنت متأكد إني فهمت الطلب صح، فما نفذته. راجع التفاصيل وعدّلها وبعدين أكّد.",
        "I was not confident I understood that, so I did not do it. "
        "Check the details, edit them, and confirm.",
    ),
    TASK_NOT_STARTABLE: (
        "ما بقدر أبدأ هاي المهمة — بس المهام اللي لسه ما بدأت بتنبدأ.",
        "I cannot start that task — only a task that has not started yet can "
        "be started.",
    ),
    PROGRESS_LOCKED: (
        "ما بقدر أحدّث نسبة الإنجاز — المهمة صارت بمرحلة المراجعة أو خلصت.",
        "I cannot update the percentage — the task is already in review or "
        "finished.",
    ),
    PROGRESS_DECREASE_UNCONFIRMED: (
        "النسبة اللي حكيتها أقل من المسجّلة. إذا بدك تصحّحها، أكّد التصحيح.",
        "The percentage you gave is lower than the one on record. "
        "If that is a correction, confirm it explicitly.",
    ),
    PROGRESS_OUT_OF_RANGE: (
        "نسبة الإنجاز لازم تكون بين 0 و100.",
        "Progress has to be between 0 and 100.",
    ),
    REVIEW_NOT_REQUIRED: (
        "هاي المهمة ما بتحتاج مراجعة استشاري، فما بعتها.",
        "That task does not need a Consultant review, so I did not send it.",
    ),
    REVIEW_NOT_COMPLETE: (
        "ما بقدر أبعتها للمراجعة قبل ما توصل 100%.",
        "I cannot send it for review before it reaches 100%.",
    ),
    DELETION_NOT_CONFIRMED: (
        "الحذف بدو تأكيد صريح منك، فما حذفت إشي.",
        "Deleting needs your explicit confirmation, so I deleted nothing.",
    ),
}


class VoiceActionError(HTTPException):
    def __init__(
        self,
        code: str,
        *,
        detail: str,
        status_code: int = 422,
        text_ar: str | None = None,
        text_en: str | None = None,
        details: dict | None = None,
    ) -> None:
        super().__init__(status_code=status_code, detail=detail)
        arabic, english = _MESSAGES.get(code, _MESSAGES[ACTION_FAILED])
        self.error_code = code
        self.text_ar = text_ar or arabic
        self.text_en = text_en or english
        self.failure_details = details or {}

    @property
    def failure(self) -> "ActionFailure":
        return ActionFailure(
            error_code=self.error_code,
            text_ar=self.text_ar,
            text_en=self.text_en,
            detail=str(self.detail),
            status_code=self.status_code,
            details=self.failure_details,
        )


def missing_field_failure(paths: list[str]) -> VoiceActionError:
    from app.services.voice_action_requirements import prompt_for

    questions_ar: list[str] = []
    questions_en: list[str] = []
    for path in paths:
        prompt = prompt_for(path)
        if prompt is None:
            continue
        questions_ar.append(prompt.question_ar)
        questions_en.append(prompt.question_en)
    detail = "Required clarification is still missing: " + ", ".join(paths)
    if not questions_ar:
        return VoiceActionError(
            CLARIFICATION_REQUIRED, detail=detail, status_code=409
        )
    return VoiceActionError(
        CLARIFICATION_REQUIRED,
        detail=detail,
        status_code=409,
        text_ar="ما نفذت الطلب لأنه لسه بدي أعرف: " + " ".join(questions_ar),
        text_en=(
            "I did not do that because I still need to know: "
            + " ".join(questions_en)
        ),
        details={"missingFields": list(paths)},
    )

_DETAIL_PATTERNS: tuple[tuple[str, str], ...] = (
    ("authorized recipient is required", RECIPIENT_REQUIRED),
    ("select one responsible person", RECIPIENT_REQUIRED),
    ("outside your authorized project contacts", RECIPIENT_NOT_ALLOWED),
    ("recipient is not available", RECIPIENT_NOT_ALLOWED),
    ("owner as the only recipient", RECIPIENT_NOT_ALLOWED),
    ("no available owner", RECIPIENT_NOT_ALLOWED),
    ("required clarification is still missing", CLARIFICATION_REQUIRED),
    ("required photos", EVIDENCE_REQUIRED),
    ("changed after review", STALE_TARGET),
    ("refresh the voice command", STALE_TARGET),
    ("a target task is required", TARGET_TASK_REQUIRED),
    ("target task is unavailable", TARGET_TASK_NOT_FOUND),
    ("a target issue is required", TARGET_ISSUE_REQUIRED),
    ("no assignee was selected", ASSIGNEE_REQUIRED),
    ("every assignee must be an active", ASSIGNEE_NOT_ELIGIBLE),
    ("assigned project manager is eligible", ASSIGNEE_NOT_ELIGIBLE),
    ("execution tasks may only be assigned", ASSIGNEE_NOT_ELIGIBLE),
    ("cannot be assigned to a", ASSIGNEE_NOT_ELIGIBLE),
    ("duplicate task assignees", ASSIGNEE_NOT_ELIGIBLE),
    ("no new date was provided", DATE_REQUIRED),
    ("no change was provided", NO_CHANGE_REQUESTED),
    ("must be reviewed and edited before execution", NEEDS_REVIEW_BEFORE_EXECUTION),
    ("only a to do task can be started", TASK_NOT_STARTABLE),
    ("progress is locked by workflow", PROGRESS_LOCKED),
    ("progress decrease requires", PROGRESS_DECREASE_UNCONFIRMED),
    ("progress must be between", PROGRESS_OUT_OF_RANGE),
    ("does not require consultant review", REVIEW_NOT_REQUIRED),
    ("progress must be 100%", REVIEW_NOT_COMPLETE),
    ("requires an explicit confirmation", DELETION_NOT_CONFIRMED),
)


def classify(exc: HTTPException) -> ActionFailure:
    if isinstance(exc, VoiceActionError):
        return exc.failure
    status = int(getattr(exc, "status_code", 0) or 0)
    detail = str(getattr(exc, "detail", "") or "")
    lowered = detail.casefold()

    code = None
    for phrase, candidate in _DETAIL_PATTERNS:
        if phrase in lowered:
            code = candidate
            break
    if code is None:
        code = {
            400: VALIDATION_ERROR,
            403: PERMISSION_DENIED,
            404: NOT_FOUND,
            409: WORKFLOW_CONFLICT,
            422: VALIDATION_ERROR,
            503: SERVICE_UNAVAILABLE,
        }.get(status, ACTION_FAILED)
    return failure(code, detail=detail, status_code=status)


def failure(code: str, *, detail: str = "", status_code: int | None = None,
            details: dict | None = None) -> ActionFailure:
    arabic, english = _MESSAGES.get(code, _MESSAGES[ACTION_FAILED])
    return ActionFailure(
        error_code=code,
        text_ar=arabic,
        text_en=english,
        detail=detail,
        status_code=status_code,
        details=details or {},
    )


_SUCCESS: dict[str, tuple[str, str]] = {
    "CREATE_TASK": ("تم إنشاء المهمة.", "The task was created."),
    "START_TASK": ("تم بدء المهمة.", "The task was started."),
    "UPDATE_TASK_PROGRESS": ("تم تحديث نسبة الإنجاز.", "Progress was updated."),
    "UPDATE_TASK_SCHEDULE": ("تم تحديث موعد المهمة.", "The task dates were updated."),
    "UPDATE_TASK_ASSIGNMENT": ("تم تحديث المسؤول عن المهمة.", "The task assignment was updated."),
    "UPDATE_TASK_PRIORITY": ("تم تغيير أولوية المهمة.", "The task priority was changed."),
    "UPDATE_TASK_DETAILS": ("تم تحديث تفاصيل المهمة.", "The task details were updated."),
    "DELETE_TASK": ("تم حذف المهمة.", "The task was deleted."),
    "SUBMIT_TASK_FOR_REVIEW": ("تم إرسال المهمة للمراجعة.", "The task was sent for review."),
    "CREATE_ISSUE": ("تم تسجيل المشكلة.", "The issue was recorded."),
    "UPDATE_ISSUE_STATUS": ("تم تحديث حالة المشكلة.", "The issue was updated."),
    "ASSIGN_ISSUE": ("تم تحديث المسؤول عن المشكلة.", "The issue assignment was updated."),
    "CREATE_FIELD_SUBMISSION": ("تم إرسال التقرير للمهندس للمراجعة.", "Your report was sent for engineer review."),
    "ADD_TASK_NOTE": ("تمت إضافة الملاحظة.", "The note was added."),
    "CREATE_SITE_REPORT_DRAFT": ("تم تجهيز مسودة تقرير الموقع.", "The site report draft is ready."),
    "CREATE_PROJECT": ("تم إنشاء المشروع.", "The project was created."),
    "CREATE_TASK_MESSAGE": ("تم إرسال الرسالة على المهمة.", "The message was posted on the task."),
    "PREPARE_CONSULTANT_REVIEW": ("تم تسجيل قرار المراجعة.", "The review decision was recorded."),
    "CREATE_DESIGN_CHANGE_REPORT": ("تم تسجيل طلب تغيير التصميم.", "The design change was recorded."),
    "SEND_PROJECT_MESSAGE": ("تم إرسال الرسالة.", "The message was sent."),
    "SEND_OWNER_UPDATE": ("تم إرسال الرسالة لصاحب المشروع.", "The update was sent to the project owner."),
    "CREATE_COST_CLAIM": (
        "تم تسجيل المصروف كمطالبة تكلفة، وبيظهر بالميزانية بعد ما يعتمده الاستشاري.",
        "The expense was recorded as a cost claim; it counts against the budget once the consultant certifies it.",
    ),
    "UPDATE_PROJECT_BUDGET": ("تم تعديل الميزانية الكلية للمشروع.", "The project's total budget was updated."),
}


def success_message(action_type: str, language: str | None) -> str:
    arabic, english = _SUCCESS.get(
        str(action_type), ("تمام، تم تنفيذ الطلب.", "Done.")
    )
    return arabic if str(language or "").startswith("ar") else english
