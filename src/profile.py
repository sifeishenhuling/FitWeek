"""档案校验与空闲时段解析模块。负责人：界面与周历组。"""


def validate_profile(data: dict) -> dict:
    """校验并规范化档案原始数据，返回可直接构造 Profile 的 dict。

    参数：data —— 界面表单收集的原始字典，键名见 models.Profile。
    返回：规范化后的 dict。
    异常：字段缺失或非法时抛 ValueError，信息用中文且指明字段名。

    TODO(界面与周历组)：实现身高/体重为正数、目标与经验枚举校验、日期格式校验。
    """
    raise NotImplementedError("请界面与周历组实现 validate_profile，详见接口规范.md 3.1")


def parse_free_slots(data: dict) -> list:
    """把界面填写的空闲时段规范化为 [{day, start, end}, ...]。

    参数：data —— 含 free_slots 原始列表的字典。
    返回：剔除空项、校验 start < end 后的列表；day 为 0(周一)~6(周日)。
    异常：时间格式非法或 start >= end 时抛 ValueError。

    TODO(界面与周历组)：实现。
    """
    raise NotImplementedError("请界面与周历组实现 parse_free_slots，详见接口规范.md 3.1")
