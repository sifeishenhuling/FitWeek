"""周报统计模块。负责人：少量开发+实验报告组。"""


def weekly_summary(plan: dict, checkins: list, weights: list) -> dict:
    """统计本周完成率、总训练时长与体重趋势。

    参数：plan —— WeekPlan 的 dict；checkins —— [CheckIn dict]；
          weights —— [{'date':'YYYY-MM-DD','weight_kg':float}, ...]
    返回：{completion_rate(0~1), total_minutes(int), weight_series(list), target_line(float|None)}
    规则：plan 为空时 completion_rate 返回 0，禁止除零。

    TODO(少量开发+实验报告组)：实现；统计结果直接用于界面周报与报告数据。
    """
    raise NotImplementedError("请少量开发+实验报告组实现 weekly_summary，详见接口规范.md 3.5")
