"""iaa 配置读写相关的异常。"""

from pydantic import ValidationError


class ProfileValidationError(Exception):
    """配置字段校验失败。

    携带无效的顶层字段名，供界面引导用户把这些字段重置为默认值。
    """

    def __init__(self, invalid_fields: list[str], error_details: str) -> None:
        """构造异常。

        :param invalid_fields: 校验失败的顶层字段名。
        :param error_details: 逐条错误详情，供界面展示。
        """
        self.invalid_fields = invalid_fields
        """校验失败的顶层字段名。"""
        self.error_details = error_details
        """逐条错误详情。"""
        super().__init__(f'配置校验失败: {", ".join(invalid_fields)}\n\n{error_details}')


def get_invalid_field_names(e: ValidationError) -> tuple[list[str], str]:
    """从 Pydantic 校验错误中提取顶层字段名与详情文本。

    :param e: Pydantic 校验错误。
    :returns: ``(字段名列表, 详情文本)``。
    """
    fields: set[str] = set()
    details: list[str] = []
    for err in e.errors():
        if err['loc']:
            fields.add(str(err['loc'][0]))
        input_val = repr(err.get('input', ''))[:50]
        msg = err['msg']
        loc = '.'.join(str(item) for item in err['loc']) if err['loc'] else 'unknown'
        details.append(f'  - {loc}: {msg} (input: {input_val})')

    return sorted(fields), '\n'.join(details)
