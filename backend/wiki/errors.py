"""wiki 도메인 에러 (docs/CONVENTIONS.md §3).

Job 실패 사유에는 `<CODE>: <default_detail>`로 남는다 (docs/SPEC.md §5).
"""

from config.exceptions import ApiError


class CitationVerificationFailed(ApiError):
    status_code = 422
    default_code = "citation_verification_failed"
    default_detail = "인용문이 원문 구간과 일치하지 않아 위키 반영을 중단했습니다."


class LlmOutputInvalid(ApiError):
    status_code = 502
    default_code = "llm_output_invalid"
    default_detail = "LLM 응답을 해석하지 못했습니다."


class VersionConflict(ApiError):
    status_code = 409
    default_code = "version_conflict"
    default_detail = "기준 버전이 최신이 아닙니다. 새로고침 후 다시 시도하세요."


class ProposalNotPending(ApiError):
    status_code = 409
    default_code = "proposal_not_pending"
    default_detail = "이미 처리된 제안입니다."
