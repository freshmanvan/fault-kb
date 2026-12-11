"""生成一批样例故障文档（.docx），用于 I2 导入链路联调与召回验证。

为什么不用真实文档：真实资料可能涉密且要客户提供；先用结构相近的样例把
「解析 → 切片 → 索引 → 检索 → 定位」跑通，换成真文档时不需要改任何代码。

用法：
    python scripts/make-sample-docs.py                      # 默认 D:\kb-test-docs
    python scripts/make-sample-docs.py -OutDir D:\tmp\docs -Count 3
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "services" / "api"))

from app.ingest.docx_writer import build_docx_from_blocks  # noqa: E402

# 每篇：(文件名, 标题, 块序列)
# 块类型：("heading",(level,text)) / ("paragraph",text) / ("table",rows) / ("image",descr)
DOCS: list[tuple[str, str, list[tuple[str, object]]]] = [
    (
        "01_通信中断故障处理手册.docx",
        "通信中断故障处理手册",
        [
            ("heading", (1, "1 适用范围")),
            ("paragraph", "本手册适用于现场控制柜与上位机之间通信中断类故障的排查与处置，"
                          "覆盖网线松动、交换机端口异常、通信模块死机、IP 冲突四种常见原因。"),
            ("heading", (1, "2 故障现象")),
            ("heading", (2, "2.1 网口指示灯不亮")),
            ("paragraph", "控制柜通信模块的 LINK 灯不亮，上位机显示“设备离线”。"
                          "多数情况是网线水晶头松动或网线被压断。"),
            ("image", "图1 通信模块面板指示灯位置"),
            ("heading", (2, "2.2 指示灯正常但数据不上送")),
            ("paragraph", "LINK 灯常亮、ACT 灯不闪烁，说明物理链路正常但无数据交互，"
                          "优先怀疑通信模块死机或 IP 地址冲突。"),
            ("heading", (1, "3 处置步骤")),
            ("table", [
                ["现象", "可能原因", "处置措施"],
                ["LINK 灯不亮", "网线松动/断线", "重新插拔两端水晶头，更换备用网线"],
                ["ACT 灯不闪", "通信模块死机", "断电重启通信模块，等待 60 秒后观察"],
                ["时通时断", "交换机端口异常", "更换交换机端口或重启交换机"],
                ["整段离线", "IP 地址冲突", "用 arp 扫描确认冲突设备并改址"],
            ]),
            ("paragraph", "处置完成后必须在上位机确认数据恢复上送不少于 5 分钟，"
                          "并在点检记录中登记本次故障与处置结果。"),
            ("heading", (1, "4 注意事项")),
            ("paragraph", "严禁带电插拔通信模块的背板连接器；更换网线前先确认该网段无生产数据正在传输。"),
        ],
    ),
    (
        "02_变频器过压报警处置指导书.docx",
        "变频器过压报警处置作业指导书",
        [
            ("heading", (1, "1 报警含义")),
            ("paragraph", "变频器报 OU（过电压）表示直流母线电压超过阈值，常见于减速时间过短、"
                          "制动单元失效或电网电压偏高。"),
            ("heading", (1, "2 排查顺序")),
            ("heading", (2, "2.1 先看减速时间")),
            ("paragraph", "负载惯性大而减速时间设置过短时，电机回馈能量无法及时消耗，母线电压抬升。"
                          "可将减速时间由 3 秒延长至 8 秒观察是否仍报警。"),
            ("heading", (2, "2.2 再查制动电阻")),
            ("paragraph", "用万用表测量制动电阻阻值，与铭牌偏差超过 10% 即判定老化；"
                          "制动单元损坏时电阻不发热但报警频发。"),
            ("heading", (2, "2.3 最后看电网电压")),
            ("paragraph", "记录三相电压，若长期高于额定值 10%，需联系供电部门或加装稳压装置。"),
            ("heading", (1, "3 复位与验证")),
            ("paragraph", "排除原因后按 RESET 键复位，空载运行 10 分钟，再带载观察 30 分钟，"
                          "期间不得出现 OU 报警。"),
        ],
    ),
    (
        "03_液压系统压力不足故障分析.docx",
        "液压系统压力不足故障分析与处理",
        [
            ("heading", (1, "1 故障描述")),
            ("paragraph", "液压站压力表读数低于设定值 60%，执行机构动作缓慢无力，"
                          "系统伴随轻微异响。"),
            ("heading", (1, "2 原因分析")),
            ("heading", (2, "2.1 液压油量不足或吸油滤芯堵塞")),
            ("paragraph", "油位低于下限或吸油滤芯堵塞会造成吸空，泵体发出异常噪声，"
                          "压力随之下降。检查油位并清洗或更换滤芯。"),
            ("heading", (2, "2.2 溢流阀调压失效")),
            ("paragraph", "溢流阀阀芯卡滞或弹簧疲劳会导致系统压力建立不起来，"
                          "表现为压力表指针抖动且调压无效。需拆解清洗或整体更换。"),
            ("heading", (2, "2.3 油泵内泄")),
            ("paragraph", "柱塞泵配油盘磨损后内泄增大，空载压力正常但带载压力明显不足，"
                          "可用流量计测量实际输出流量判断。"),
            ("heading", (1, "3 处置要点")),
            ("table", [
                ["检查项", "判定标准", "处置"],
                ["油位", "高于下限 1/3 以上", "补加同牌号液压油"],
                ["吸油滤芯", "无堵塞、无破损", "清洗或更换"],
                ["溢流阀", "调压线性、无卡滞", "拆洗或更换"],
                ["油泵流量", "额定流量 90% 以上", "更换油泵"],
            ]),
        ],
    ),
    (
        "04_温度传感器漂移校准规范.docx",
        "温度传感器漂移校准规范",
        [
            ("heading", (1, "1 适用对象")),
            ("paragraph", "本规范适用于 PT100 与热电偶温度传感器的周期性校准与漂移判定。"),
            ("heading", (1, "2 校准条件")),
            ("paragraph", "环境温度 20±5 摄氏度，相对湿度小于 80%，校准前传感器需在环境中静置 30 分钟。"),
            ("heading", (1, "3 判定标准")),
            ("paragraph", "与标准温度计比对，偏差在 ±0.5 摄氏度以内为合格；"
                          "连续两个周期偏差同向增大判为漂移老化，直接更换。"),
            ("heading", (1, "4 记录要求")),
            ("paragraph", "校准记录须包含编号、安装位置、标准值、示值、偏差与校准人，"
                          "记录保存不少于两个校准周期。"),
        ],
    ),
    (
        "05_电气柜过热隐患排查手册.docx",
        "电气柜过热隐患排查手册",
        [
            ("heading", (1, "1 过热危害")),
            ("paragraph", "电气柜内部温度每升高 10 摄氏度，绝缘材料老化速度约翻倍，"
                          "长期过热会导致端子氧化、接触电阻增大并最终烧蚀母排。"),
            ("heading", (1, "2 常见诱因")),
            ("heading", (2, "2.1 散热通道受阻")),
            ("paragraph", "过滤棉积尘、风扇损坏、柜顶出风口堵塞都会使柜内温升明显。"
                          "现场可用红外测温仪对比柜内外温差，超过 15 摄氏度需检查散热。"),
            ("image", "图2 柜顶出风口与风扇布置"),
            ("heading", (2, "2.2 接线端子松动")),
            ("paragraph", "大电流回路端子松动会产生接触电阻发热，热像仪下呈明显热点。"
                          "断电后按力矩要求复紧，防止发热反复。"),
            ("heading", (2, "2.3 负载长期超载")),
            ("paragraph", "超出断路器额定电流长期运行会让母排与电缆持续高温，"
                          "需核算实际负载并调整运行方式。"),
            ("heading", (1, "3 排查清单")),
            ("table", [
                ["检查部位", "合格判据", "工具"],
                ["柜内温度", "不高于环境温度 15 摄氏度", "红外测温仪"],
                ["端子温度", "相邻端子温差小于 10 摄氏度", "热像仪"],
                ["过滤棉", "无明显积尘", "目视"],
                ["风扇", "运转平稳、无卡滞", "听音/测转速"],
            ]),
            ("paragraph", "排查发现热点必须当班处理并记录；无法当班处理时上报并加密巡检频次。"),
        ],
    ),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="生成样例故障文档（docx）")
    parser.add_argument("-OutDir", default="D:\\kb-test-docs", help="输出目录")
    parser.add_argument("-Count", type=int, default=len(DOCS), help="生成前 N 篇")
    parser.add_argument("--force", action="store_true", help="覆盖已存在文件")
    args = parser.parse_args()

    out_dir = Path(args.OutDir)
    out_dir.mkdir(parents=True, exist_ok=True)

    made = 0
    for filename, title, blocks in DOCS[: max(1, args.Count)]:
        target = out_dir / filename
        if target.exists() and not args.force:
            print(f"skip  {target.name}（已存在，加 --force 覆盖）")
            continue
        build_docx_from_blocks(target, blocks, title=title, author="kb-sample")
        size = target.stat().st_size
        print(f"write {target.name}  ({size} bytes)")
        made += 1

    print(f"\n完成：{made} 篇 → {out_dir}")
    print("导入方式（I2 完成后）：POST /api/v1/imports/word（multipart files）或 /files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
