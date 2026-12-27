#!/usr/bin/env python3
"""Summarize a two-person timeline. Input is limited to time and speaker."""
import argparse
import csv
import json
import re
from datetime import datetime
from statistics import mean, median
import sys

PEOPLE = ("我", "对方")
STAMP = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:\d\d)?")


def seconds_summary(gaps, cap):
    short = [v for v in gaps if v <= cap]
    return {
        "次数": len(gaps),
        "中位秒数": round(median(gaps), 3) if gaps else None,
        "平均秒数": round(mean(gaps), 3) if gaps else None,
        "超过上限次数": len(gaps) - len(short),
        "剔除超限后平均秒数": round(mean(short), 3) if short else None,
    }


def summarize(stream, hours=(8, 24), cap_minutes=60):
    reader = csv.reader(stream, strict=True)
    if next(reader, []) != ["timestamp", "speaker"]:
        raise ValueError("只接受 timestamp,speaker 两列，先在本地去除正文和个人信息。")
    counts = {s: 0 for s in PEOPLE}
    gaps = {s: [] for s in PEOPLE}
    openings = {h: {s: {"次数": 0, "其中同一人接续": 0} for s in PEOPLE}
                for h in sorted(set(hours))}
    prev = speaker = None
    for row in reader:
        if not row:
            continue
        n = reader.line_num
        if len(row) != 2 or row[1].strip() not in PEOPLE:
            raise ValueError(f"第 {n} 行应有两列，发言人只能是我或对方。")
        raw, who = (v.strip() for v in row)
        try:
            if not STAMP.fullmatch(raw):
                raise ValueError
            stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(f"第 {n} 行需要有效的 ISO 日期和时间。") from None
        counts[who] += 1
        if prev is not None:
            if stamp.utcoffset() != prev.utcoffset():
                raise ValueError(f"第 {n} 行时区偏移不一致，请先统一时区。")
            seconds = (stamp - prev).total_seconds()
            if seconds < 0:
                raise ValueError(f"第 {n} 行时间倒序，请先确认时间线。")
            if who != speaker:
                gaps[who].append(seconds)
            for h, record in openings.items():
                if seconds >= h * 3600:
                    record[who]["次数"] += 1
                    if who == speaker:
                        record[who]["其中同一人接续"] += 1
        prev, speaker = stamp, who
    if not all(counts.values()):
        raise ValueError("每人至少需要一条消息，缺失一方时不比较。")
    return {
        "消息数": counts,
        "沉默后发言_门槛小时": openings,
        "换人间隔_按后发者": {s: seconds_summary(gaps[s], cap_minutes * 60) for s in PEOPLE},
        "另算均值时的上限分钟": cap_minutes,
        "说明": "计相邻记录，含跨夜。换人未必是回复，沉默后发言未必是邀约。null 表示无样本。",
    }


def positive(raw):
    value = int(raw)
    if value < 1:
        raise argparse.ArgumentTypeError("请输入正整数。")
    return value


def main():
    parser = argparse.ArgumentParser(description="本地统计双人消息间隔，仅接受 timestamp,speaker 两列。")
    parser.add_argument("csv", help="按时间顺序排列的 UTF-8 文件")
    parser.add_argument("--hours", nargs="+", type=positive, default=[8, 24],
                        help="沉默门槛，可指定多个小时数，默认 8 24")
    parser.add_argument("--cap-minutes", type=positive, default=60,
                        help="另算均值时排除大于此分钟数的间隔，默认 60")
    args = parser.parse_args()
    try:
        with open(args.csv, encoding="utf-8-sig", newline="") as stream:
            report = summarize(stream, args.hours, args.cap_minutes)
    except (OSError, UnicodeError, csv.Error):
        sys.exit("无法读取文件，请检查权限、UTF-8 编码与 CSV 格式。")
    except ValueError as error:
        sys.exit(str(error))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
