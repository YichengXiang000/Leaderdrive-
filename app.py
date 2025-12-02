import random
import csv
from flask import Flask, render_template, jsonify, request
import re
import os

# --- 文件路径和加载函数 ---
# 已更新为新的、更可靠的文件名。请确保此文件位于与 app.py 相同的目录下。
CSV_FILEPATH = 'employee_data.txt'


def load_employee_data(filename):
    """从 TXT 文件中加载员工数据，并根据工号判断 senior 状态"""
    data = []

    # 核心逻辑: 判断工号是否以 '0' 开头
    senior_pattern = re.compile(r'^0')

    # --- 手动解析 TXT 文件 ---
    try:
        # 使用 'utf-8' 编码读取文件，这是最标准的编码
        with open(filename, 'r', encoding='utf-8') as f:
            lines = f.readlines()

            if not lines:
                raise ValueError("文件内容为空。")

            # 假设第一行是头部
            header_line = lines[0].strip()
            # 兼容性处理: 如果头部包含 BOM (通常是 Windows Excel 导致)
            if header_line.startswith('\ufeff'):
                header_line = header_line[1:]

            headers = [h.strip() for h in header_line.split(',')]

            # 检查关键字段是否存在
            if '人员编号' not in headers or '姓名' not in headers or '部门' not in headers:
                raise ValueError(f"文件头部格式不正确。找到的头部: {headers}")

            # 获取关键字段的索引
            id_idx = headers.index('人员编号')
            name_idx = headers.index('姓名')
            dept_idx = headers.index('部门')

            # 从第二行开始遍历数据
            for line in lines[1:]:
                line = line.strip()
                if not line:
                    continue

                parts = [p.strip() for p in line.split(',')]

                if len(parts) < max(id_idx, name_idx, dept_idx) + 1:
                    continue

                emp_id_raw = parts[id_idx]
                name = parts[name_idx]

                # 根据规则判断 senior 状态：工号以 '0' 开头
                is_senior = bool(senior_pattern.match(emp_id_raw))

                data.append({
                    "id": emp_id_raw,
                    "name": name,
                    "dept": parts[dept_idx] if len(parts) > dept_idx else '未知部门',
                    "senior": is_senior,
                })

        # 统计资深员工数量
        senior_count = sum(1 for e in data if e['senior'])
        print(f"成功加载 {len(data)} 条员工数据。其中资深员工(工号0开头): {senior_count} 人。")
        return data

    except FileNotFoundError:
        print(f"致命错误：未找到名单文件 '{filename}'。请检查文件名和路径是否正确。")
    except Exception as e:
        print(f"加载文件失败: {e}")

    # 如果加载失败，使用少量模拟数据作为后备
    print("警告：加载清单失败，使用后备模拟数据。")
    return [
        {"id": "00001", "name": "后备员工A", "dept": "后备部门", "senior": True},
        {"id": "24001", "name": "后备员工B", "dept": "后备部门", "senior": False},
        {"id": "01001", "name": "后备员工C", "dept": "后备部门", "senior": True},
    ]


# --- 员工数据加载和配置 ---
EMPLOYEE_DATA = load_employee_data(CSV_FILEPATH)

# --- 抽奖配置 ---
PRIZE_CONFIG = {
    "3rd": {"name": "三等奖", "count": 5, "target": "all"},
    "2nd": {"name": "二等奖", "count": 3, "target": "senior"},
    "1st": {"name": "一等奖", "count": 1, "target": "senior"},
}

# --- 全局状态管理 ---
# 明确告诉 Flask 模板文件夹在哪里
base_dir = os.path.dirname(os.path.abspath(__file__))
template_folder = os.path.join(base_dir, 'templates')
app = Flask(__name__, template_folder=template_folder)

# 可用名单 (动态变化，已中奖的会被移除)
available_employees = list(EMPLOYEE_DATA)
# 已抽出的所有中奖者 (存储完整对象)
drawn_winners = []
# 存储当前奖项预先抽出的中奖者列表
current_prize_pool = []
# 存储当前正在抽取的奖项名称
current_prize_level = None


# --- 抽奖核心函数 ---

def get_available_list(target_group):
    """根据目标组筛选当前可抽取的员工名单，并强制排除已中奖人员"""
    # 获取所有已中奖者的ID集合
    drawn_ids = {winner['id'] for winner in drawn_winners}

    # 基础过滤：排除已中奖者
    # 注意：这里我们使用原始的 EMPLOYEE_DATA 来筛选，确保每次都基于全集进行校验，
    # 而不是依赖可能被意外修改的 available_employees 全局变量，这样更健壮。
    candidates = [emp for emp in EMPLOYEE_DATA if emp['id'] not in drawn_ids]

    if target_group == "all":
        return candidates
    elif target_group == "senior":
        # 仅选择工龄超过两年 (senior=True) 且未中奖的员工
        filtered = [emp for emp in candidates if emp.get("senior", False)]
        # print(f"当前资深员工候选人数: {len(filtered)}") # 调试用
        return filtered
    return []


def pre_draw_winners(level):
    """预先抽取当前奖项的所有中奖者"""
    global current_prize_pool, current_prize_level, available_employees

    config = PRIZE_CONFIG.get(level)
    if not config:
        return {"success": False, "message": "无效的奖项级别。"}

    draw_count = config["count"]
    target_group = config["target"]

    # 获取符合条件的可用名单 (已自动排除 drawn_winners)
    candidates = get_available_list(target_group)

    if len(candidates) < draw_count:
        target_message = "（全部员工）" if target_group == "all" else "（工龄两年以上员工）"
        return {"success": False,
                "message": f"可用名单不足，无法抽取 {config['name']} ({draw_count} 名)。\n当前符合条件人数：{len(candidates)}{target_message}"}

    # 随机抽取
    current_winners = random.sample(candidates, draw_count)
    current_prize_pool = current_winners
    current_prize_level = level

    # 安全性检查：再次确认抽出的人确实是 senior (如果是二等奖/一等奖)
    if target_group == "senior":
        for w in current_winners:
            if not w.get("senior", False):
                print(f"严重警告: 非资深员工 {w['name']} 被错误选中!")

    print(f"--- 预抽出 {config['name']} 中奖者: {[w['name'] for w in current_winners]} ---")

    return {
        "success": True,
        "prize_name": config["name"],
        "count": draw_count,
        "all_employees": [emp['name'] for emp in EMPLOYEE_DATA]  # 动画滚轮仍需全部名单
    }


# --- Flask 路由 ---

@app.route('/')
def index():
    """主页面路由，传入初始配置和名单"""
    all_employee_names = [emp['name'] for emp in EMPLOYEE_DATA]
    if not all_employee_names:
        print("警告: 员工名单为空。")

    return render_template('index.html',
                           prize_config=PRIZE_CONFIG,
                           all_employees=all_employee_names)


@app.route('/api/start_draw/<level>', methods=['POST'])
def start_draw(level):
    """开始抽取某一奖项，返回预设的中奖名单和动画所需数据"""
    global current_prize_pool
    # 重置当前奖池
    current_prize_pool = []

    result = pre_draw_winners(level)

    if result["success"]:
        result["winners"] = [w['name'] for w in current_prize_pool]
        result["winner_details"] = current_prize_pool
        return jsonify(result)
    else:
        return jsonify(result), 400


@app.route('/api/confirm_winners', methods=['POST'])
def confirm_winners():
    """确认本轮中奖者，将其正式添加到已中奖名单"""
    global drawn_winners, current_prize_pool

    # 将本轮中奖者正式加入已中奖列表
    drawn_winners.extend(current_prize_pool)

    # 打印日志确认去重状态
    ids = [w['id'] for w in current_prize_pool]
    print(f"已确认中奖者ID: {ids}，当前总中奖人数: {len(drawn_winners)}")

    current_prize_pool = []  # 清空当前奖池

    return jsonify({"success": True, "message": "中奖者已确认并记录。"})


@app.route('/api/get_current_winners', methods=['GET'])
def get_current_winners():
    """获取所有已抽出的中奖者列表"""
    return jsonify(drawn_winners)


if __name__ == '__main__':
    app.run(debug=True, port=8000)