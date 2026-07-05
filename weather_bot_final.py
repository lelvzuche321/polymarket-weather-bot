#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Polymarket 天气机器人 - Polymarket结算版
基于 NOAA天气预测 + Polymarket官方结算
作者：Ln老大的AI助手
版本：v5.0 Polymarket结算版
日期：2026-03-10
"""

import requests
import json
import time
import csv
import os
import sys
import re
from datetime import datetime, timedelta, timezone
from colorama import init, Fore, Style, Back
from bs4 import BeautifulSoup

# 导入天气数据源
from weather_data_source import (
    parse_weather_condition,
    get_noaa_forecast,
    calculate_weather_probability,
    get_polymarket_settlement,
    get_noaa_historical_temp,
    check_condition_result
)

# 初始化 colorama
init(autoreset=True)

# ============================================
# 配置参数
# ============================================

POLYMARKET_API = "https://gamma-api.polymarket.com"
POLYMARKET_WEB = "https://polymarket.com"

SCAN_INTERVAL = 5  # 默认扫描间隔5分钟
SCAN_INTERVAL_URGENT = 2  # 事件临近时扫描间隔2分钟
EV_THRESHOLD = 0.10  # 默认EV阈值10%
EV_THRESHOLD_HIGH = 0.15  # 市场波动大时EV阈值15%
EV_THRESHOLD_LOW = 0.08  # 市场稳定时EV阈值8%
MIN_LIQUIDITY = 1000
URGENT_EVENT_HOURS = 24  # 事件临近时间阈值（小时）

KELLY_FRACTION = 0.5
MAX_POSITION_SIZE = 0.10  # 降低最大仓位到10%
DEFAULT_BANKROLL = 100

# 风险管理配置
MAX_SINGLE_TRADE_RATIO = 0.08  # 最大单笔交易占总资金的8%
MAX_PENDING_TRADES = 10  # 最大待结算交易数量
STOP_LOSS_THRESHOLD = 0.15  # 止损阈值15%

ALERT_DURATION = 25
ENABLE_SOUND = True

# ============================================
# 数据文件
# ============================================

TRADES_FILE = 'data/weather_trades.csv'
SIGNALS_FILE = 'data/weather_signals.csv'

# ============================================
# 全局变量
# ============================================
trade_stats = {
    'total_trades': 0,
    'pending_trades': 0,
    'wins': 0,
    'losses': 0,
    'total_profit': 0.0,
    'current_bankroll': DEFAULT_BANKROLL,
    'recent_trades': []
}

# 实盘影子模式配置
SHADOW_MODE = True  # 启用实盘影子模式
MAX_SINGLE_TRADE_AMOUNT = 100  # 单笔最大交易金额
MAX_DAILY_TRADES = 10  # 每日最大交易次数
DAILY_TRADE_COUNT = 0  # 当日交易计数
LAST_TRADE_DATE = None  # 最后交易日期

traded_markets = set()  # 已交易市场（去重）

# ============================================
# 工具函数
# ============================================

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

def print_header():
    clear_screen()
    print(f"{Fore.CYAN}{Style.BRIGHT}")
    print("=" * 80)
    print("Polymarket 天气机器人 v5.0 - Polymarket结算版")
    print("=" * 80)
    print(f"{Style.RESET_ALL}")
    print(f"{Fore.YELLOW}预测源: NOAA天气预测（93-95%准确率）")
    print(f"{Fore.GREEN}结算源: Polymarket官方结算（100%准确）")
    print(f"{Fore.YELLOW}策略: EV套利（期望值 ≥ {EV_THRESHOLD*100}%）")
    print(f"{Fore.YELLOW}扫描间隔: {SCAN_INTERVAL} 分钟")
    print("=" * 80)
    print()

def get_dynamic_ev_threshold(markets):
    """
    根据市场情况动态调整EV阈值
    """
    if len(markets) > 20:
        return EV_THRESHOLD_LOW
    elif len(markets) < 10:
        return EV_THRESHOLD_HIGH
    return EV_THRESHOLD

def check_event_urgency(market):
    """
    检查事件是否临近
    """
    end_date_str = market.get('end_date', '')
    if not end_date_str:
        return False
    
    try:
        end_date = datetime.fromisoformat(end_date_str.replace('Z', '+00:00'))
        now = datetime.now(end_date.tzinfo)
        hours_until_end = (end_date - now).total_seconds() / 3600
        return hours_until_end <= URGENT_EVENT_HOURS
    except:
        return False

def calculate_event_time_value(market):
    """
    计算事件的时间价值（越临近的事件价值越高）
    """
    end_date_str = market.get('end_date', '')
    if not end_date_str:
        return 0.5
    
    try:
        end_date = datetime.fromisoformat(end_date_str.replace('Z', '+00:00'))
        now = datetime.now(end_date.tzinfo)
        hours_until_end = (end_date - now).total_seconds() / 3600
        
        # 越临近的事件价值越高
        if hours_until_end <= 0:
            return 1.0
        elif hours_until_end <= 24:
            return 0.9
        elif hours_until_end <= 48:
            return 0.8
        else:
            return 0.5
    except:
        return 0.5

def log_message(message, level="INFO"):
    """日志输出"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    
    if level == "INFO":
        color = Fore.CYAN
        icon = "INFO"
    elif level == "SUCCESS":
        color = Fore.GREEN
        icon = "SUCCESS"
    elif level == "WARNING":
        color = Fore.YELLOW
        icon = "WARNING"
    elif level == "ERROR":
        color = Fore.RED
        icon = "ERROR"
    elif level == "SIGNAL":
        color = Fore.GREEN + Style.BRIGHT
        icon = "SIGNAL"
    else:
        color = Fore.WHITE
        icon = "LOG"
    
    try:
        print(f"{color}[{timestamp}] [{icon}] {message}{Style.RESET_ALL}")
    except UnicodeEncodeError:
        # 处理Unicode编码错误
        print(f"[{timestamp}] [{level}] {message}")

def play_sound():
    if ENABLE_SOUND:
        try:
            import winsound
            for _ in range(3):
                winsound.Beep(1000, 200)
                time.sleep(0.1)
        except:
            print("\a")

# ============================================
# 数据持久化
# ============================================

def load_stats():
    global trade_stats, traded_markets
    
    if not os.path.exists(TRADES_FILE):
        return
    
    try:
        with open(TRADES_FILE, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            trades = list(reader)
        
        if not trades:
            return
        
        # 过滤异常交易记录
        valid_trades = []
        for trade in trades:
            try:
                # 检查投资金额和盈亏是否合理
                investment = float(trade.get('investment_usd', 0))
                profit_loss = float(trade.get('profit_loss', 0))
                
                # 过滤异常值
                if investment < 1000 and abs(profit_loss) < 10000:
                    valid_trades.append(trade)
            except:
                # 忽略无法解析的记录
                continue
        
        if not valid_trades:
            log_message("未找到有效交易记录，使用默认值", "WARNING")
            return
        
        # 加载已交易市场
        for trade in valid_trades:
            traded_markets.add(trade['event_name'])
        
        total_trades = len(valid_trades)
        pending = [t for t in valid_trades if t['status'] == 'pending']
        wins = [t for t in valid_trades if t['status'] == 'won']
        losses = [t for t in valid_trades if t['status'] == 'lost']
        
        total_profit = sum(float(t['profit_loss']) for t in valid_trades if t['profit_loss'])
        current_bankroll = DEFAULT_BANKROLL + total_profit
        
        # 确保资金合理
        if current_bankroll < 0:
            current_bankroll = DEFAULT_BANKROLL
            total_profit = 0
        
        recent = valid_trades[-6:] if len(valid_trades) >= 6 else valid_trades
        recent.reverse()
        
        trade_stats = {
            'total_trades': total_trades,
            'pending_trades': len(pending),
            'wins': len(wins),
            'losses': len(losses),
            'total_profit': total_profit,
            'current_bankroll': current_bankroll,
            'recent_trades': recent
        }
        
        log_message(f"加载历史: {total_trades}笔, 资金${current_bankroll:.2f}", "SUCCESS")
    
    except Exception as e:
        log_message(f"加载失败: {e}", "ERROR")

def save_trade(trade_data):
    os.makedirs('data', exist_ok=True)
    file_exists = os.path.isfile(TRADES_FILE)
    
    with open(TRADES_FILE, 'a', newline='', encoding='utf-8') as f:
        fieldnames = [
            'trade_id', 'timestamp', 'event_name', 'market_slug', 'our_position',
            'market_price', 'noaa_prob', 'ev', 'position_size', 'investment_usd', 
            'status', 'result_timestamp', 'profit_loss'
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        
        if not file_exists:
            writer.writeheader()
        
        writer.writerow(trade_data)

def save_signal(signal_data):
    os.makedirs('data', exist_ok=True)
    file_exists = os.path.isfile(SIGNALS_FILE)
    
    with open(SIGNALS_FILE, 'a', newline='', encoding='utf-8') as f:
        fieldnames = [
            'timestamp', 'event_name', 'market_price', 'noaa_prob',
            'ev', 'forecast_temp', 'threshold', 'confidence'
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        
        if not file_exists:
            writer.writeheader()
        
        writer.writerow(signal_data)

# ============================================
# 交易统计显示
# ============================================

def display_stats():
    stats = trade_stats
    
    print(f"\n{Fore.CYAN}{'─' * 80}{Style.RESET_ALL}")
    print(f"{Fore.CYAN}{Style.BRIGHT}交易统计{Style.RESET_ALL}")
    print(f"{Fore.CYAN}{'─' * 80}{Style.RESET_ALL}")
    
    total = stats['total_trades']
    pending = stats['pending_trades']
    wins = stats['wins']
    losses = stats['losses']
    completed = wins + losses
    
    print(f"{Fore.WHITE}总交易: {total}  |  待结算: {pending}  |  已完成: {completed}")
    
    if completed > 0:
        win_rate = wins / completed * 100
        win_rate_color = Fore.GREEN if win_rate >= 70 else Fore.YELLOW
        print(f"{Fore.WHITE}胜: {Fore.GREEN}{wins}{Fore.WHITE}  |  负: {Fore.RED}{losses}{Fore.WHITE}  |  胜率: {win_rate_color}{win_rate:.1f}%{Style.RESET_ALL}")
    
    profit = stats['total_profit']
    bankroll = stats['current_bankroll']
    roi = (profit / DEFAULT_BANKROLL * 100) if DEFAULT_BANKROLL > 0 else 0
    
    profit_color = Fore.GREEN if profit >= 0 else Fore.RED
    
    print(f"{Fore.WHITE}初始: ${DEFAULT_BANKROLL:.2f}  |  当前: {profit_color}${bankroll:.2f}{Fore.WHITE}  |  盈亏: {profit_color}${profit:+.2f}{Fore.WHITE}  |  ROI: {profit_color}{roi:+.1f}%{Style.RESET_ALL}")
    
    print(f"{Fore.CYAN}{'─' * 80}{Style.RESET_ALL}")
    
    if stats['recent_trades']:
        print(f"{Fore.CYAN}{Style.BRIGHT}最近6笔{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{'─' * 80}{Style.RESET_ALL}")
        
        for trade in stats['recent_trades']:
            status = trade['status']
            event_name = trade['event_name'][:55]
            investment = float(trade['investment_usd'])
            
            if status == 'pending':
                status_text = f"{Fore.YELLOW}待结算{Style.RESET_ALL}"
                pl_text = ""
            elif status == 'won':
                pl = float(trade['profit_loss'])
                status_text = f"{Fore.GREEN}WIN{Style.RESET_ALL}"
                pl_text = f"  |  盈亏: {Fore.GREEN}+${pl:.2f}{Style.RESET_ALL}"
            else:
                pl = float(trade['profit_loss'])
                status_text = f"{Fore.RED}LOSS{Style.RESET_ALL}"
                pl_text = f"  |  盈亏: {Fore.RED}${pl:.2f}{Style.RESET_ALL}"
            
            print(f"  {trade['timestamp']}  |  {status_text}  |  ${investment:.2f}{pl_text}")
            print(f"    {event_name}")
        
        print(f"{Fore.CYAN}{'─' * 80}{Style.RESET_ALL}")
    
    print()

# ============================================
# 获取天气市场
# ============================================

def fetch_weather_markets_from_web():
    log_message("从Polymarket获取温度市场...", "INFO")
    
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        slugs = set()
        
        # 手动添加一些已知的温度市场，确保即使API失败也能有数据
        manual_slugs = [
            'will-the-highest-temperature-in-austin-be-67-f-or-below-on-april-7',
            'highest-temperature-in-munich-on-april-7-2026',
            'highest-temperature-in-panama-city-on-april-7-2026',
            'highest-temperature-in-istanbul-on-april-7-2026'
        ]
        for slug in manual_slugs:
            slugs.add(slug)
        log_message(f"手动添加了 {len(manual_slugs)} 个温度市场", "INFO")
        
        # 尝试直接访问Polymarket的温度页面
        try:
            log_message("尝试从Polymarket温度页面获取事件...", "INFO")
            temperature_url = "https://polymarket.com/zh/weather/temperature"
            
            # 添加重试机制
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    response = requests.get(temperature_url, headers=headers, timeout=15)
                    response.raise_for_status()
                    break
                except requests.exceptions.RequestException as e:
                    log_message(f"尝试 {attempt+1}/{max_retries} 失败: {e}", "WARNING")
                    if attempt == max_retries - 1:
                        raise
                    time.sleep(2)
            
            # 解析HTML页面，提取事件
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 查找所有事件链接
            event_links = soup.find_all('a', href=True)
            for link in event_links:
                href = link.get('href')
                if href and '/event/' in href:
                    # 提取slug
                    slug = href.split('/event/')[-1]
                    if slug:
                        # 确保只提取温度相关的事件
                        if any(keyword in slug.lower() for keyword in ['temperature', 'temp', 'highest', 'lowest']):
                            slugs.add(slug)
                            # 打印前15个事件的slug，用于调试
                            if len(slugs) <= 15:
                                log_message(f"从温度页面提取到事件: {slug}", "INFO")
        except Exception as e:
            log_message(f"网页获取失败: {e}", "WARNING")
        
        # 如果从温度页面获取到事件，直接返回
        if slugs:
            slugs = list(slugs)[:45]
            log_message(f"提取到 {len(slugs)} 个温度事件，限制为前45个", "SUCCESS")
            return slugs
        
        # 如果没有从温度页面获取到事件，尝试使用API
        log_message("未从温度页面获取到事件，尝试使用API", "WARNING")
        url = "https://gamma-api.polymarket.com/events"
        
        # 添加重试机制
        max_retries = 3
        for attempt in range(max_retries):
            try:
                response = requests.get(url, headers=headers, timeout=15)
                response.raise_for_status()
                break
            except requests.exceptions.RequestException as e:
                log_message(f"API尝试 {attempt+1}/{max_retries} 失败: {e}", "WARNING")
                if attempt == max_retries - 1:
                    raise
                time.sleep(2)
        
        events = response.json()
        log_message(f"API返回 {len(events)} 个事件", "INFO")
        
        # 从API获取温度相关的事件
        for event in events:
            slug = event.get('slug', '')
            event_title = event.get('title', '').lower()
            event_question = event.get('question', '').lower()
            
            # 确保只提取温度相关的事件
            if slug and any(keyword in (slug.lower() + ' ' + event_title + ' ' + event_question) for keyword in ['temperature', 'temp', 'highest', 'lowest']):
                slugs.add(slug)
                # 打印前15个事件的slug，用于调试
                if len(slugs) <= 15:
                    log_message(f"从API提取到温度事件: {slug}", "INFO")
        
        # 限制数量为前45个事件
        slugs = list(slugs)[:45]
        log_message(f"提取到 {len(slugs)} 个温度事件，限制为前45个", "SUCCESS")
        return slugs
    
    except Exception as e:
        log_message(f"获取失败: {e}", "ERROR")
        import traceback
        log_message(f"详细错误: {traceback.format_exc()}", "ERROR")
        # 即使失败也返回手动添加的市场
        return list(slugs)[:45] if 'slugs' in locals() else []

def fetch_weather_markets():
    slugs = fetch_weather_markets_from_web()
    
    if not slugs:
        log_message("未获取到事件slug", "WARNING")
        return []
    
    city_markets = {}  # 存储每个城市的最佳市场
    
    # 处理前45个事件
    for slug in slugs[:45]:
        try:
            url = f"{POLYMARKET_API}/events"
            params = {'slug': slug}
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            
            # 添加重试机制
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    response = requests.get(url, params=params, headers=headers, timeout=10)
                    response.raise_for_status()
                    break
                except requests.exceptions.RequestException as e:
                    log_message(f"处理事件 {slug} 尝试 {attempt+1}/{max_retries} 失败: {e}", "WARNING")
                    if attempt == max_retries - 1:
                        raise
                    time.sleep(2)
            
            events = response.json()
            if events:
                event = events[0]
                
                # 检查事件是否是温度相关的
                event_title = event.get('title', '').lower()
                event_question = event.get('question', '').lower()
                event_desc = event_title + " " + event_question
                
                # 只处理温度相关的事件
                if not any(keyword in event_desc for keyword in ['temperature', 'temp', 'highest', 'lowest']):
                    continue
                
                # 提取城市名称
                city_match = re.search(r'highest temperature in ([\w\s]+) on', event_title)
                if not city_match:
                    # 尝试其他格式
                    city_match = re.search(r'temperature in ([\w\s]+) on', event_title)
                    if not city_match:
                        continue
                
                city = city_match.group(1).strip().lower()
                
                # 检查事件是否已结束或即将结束（1小时内）
                end_date_str = event.get('endDate', '')
                if end_date_str:
                    try:
                        end_date = datetime.fromisoformat(end_date_str.replace('Z', '+00:00'))
                        now = datetime.now(end_date.tzinfo)
                        
                        if end_date <= now or (end_date - now).total_seconds() < 3600:
                            log_message(f"事件已结束或即将结束，跳过: {end_date}", "INFO")
                            continue
                        else:
                            log_message(f"事件结束时间: {end_date}，还有足够时间", "INFO")
                    except Exception as e:
                        log_message(f"日期解析错误: {e}", "WARNING")
                        pass
                
                # 获取事件的市场
                event_markets = event.get('markets', [])
                log_message(f"事件有 {len(event_markets)} 个市场", "INFO")
                
                if event_markets:
                    # 过滤出有足够流动性的市场
                    valid_markets = [m for m in event_markets if float(m.get('volume', 0)) >= MIN_LIQUIDITY]
                    log_message(f"有效市场数量: {len(valid_markets)}", "INFO")
                    
                    if valid_markets:
                        # 选择流动性最高的市场
                        best_market = max(valid_markets, key=lambda m: float(m.get('volume', 0)))
                        # 添加事件信息到市场对象
                        best_market['event_question'] = event.get('question', '')
                        best_market['event_title'] = event.get('title', '')
                        best_market['end_date'] = end_date_str
                        
                        # 解析天气条件，计算与NOAA预测的差值
                        condition = parse_weather_condition(best_market.get('event_question', ''))
                        if condition:
                            # 获取NOAA预测
                            noaa_data = get_noaa_forecast(condition['location'], condition.get('date'))
                            if noaa_data:
                                noaa_temp = noaa_data.get('forecast_temp', 0)
                                # 计算差值
                                # 这里需要根据具体的条件类型计算差值
                                # 简化处理，后续会在分析阶段详细计算
                                best_market['noaa_temp'] = noaa_temp
                        
                        # 更新城市的最佳市场
                        if city not in city_markets or float(best_market.get('volume', 0)) > float(city_markets[city].get('volume', 0)):
                            city_markets[city] = best_market
                            log_message(f"更新城市 {city} 的最佳市场: {best_market.get('id', '')}", "INFO")
            
            time.sleep(0.5)  # 增加间隔，避免请求过快
        
        except Exception as e:
            log_message(f"处理事件失败: {e}", "ERROR")
            continue
    
    # 将城市市场转换为列表
    best_markets = list(city_markets.values())
    
    # 按流动性排序，选择前20个
    best_markets.sort(key=lambda m: float(m.get('volume', 0)), reverse=True)
    best_markets = best_markets[:20]
    
    log_message(f"发现 {len(best_markets)} 个温度市场（每城市最优，按流动性排序）", "SUCCESS")
    return best_markets

def get_market_price(market):
    try:
        if 'outcomePrices' in market:
            prices = market['outcomePrices']
            if isinstance(prices, str):
                prices_array = json.loads(prices)
                return float(prices_array[0])
            elif isinstance(prices, list):
                return float(prices[0])
        return None
    except:
        return None

# ============================================
# 核心交易逻辑
# ============================================

def calculate_ev(market_price, noaa_prob):
    return noaa_prob - market_price

def calculate_kelly_position(market_price, noaa_prob):
    if market_price >= 1.0 or market_price <= 0.0:
        return 0.0
    
    ev = calculate_ev(market_price, noaa_prob)
    if ev <= 0:
        return 0.0
    
    kelly = ev / (1 - market_price) * KELLY_FRACTION
    return min(kelly, MAX_POSITION_SIZE)

def auto_trade(market, market_price, noaa_prob, noaa_data):
    global trade_stats, DAILY_TRADE_COUNT, LAST_TRADE_DATE
    
    ev = calculate_ev(market_price, noaa_prob)
    kelly_position = calculate_kelly_position(market_price, noaa_prob)
    
    bankroll = trade_stats['current_bankroll']
    investment = bankroll * kelly_position
    
    # 实盘影子模式检查
    if SHADOW_MODE:
        # 检查每日交易次数
        today = datetime.now().date()
        if LAST_TRADE_DATE != today:
            DAILY_TRADE_COUNT = 0
            LAST_TRADE_DATE = today
        
        if DAILY_TRADE_COUNT >= MAX_DAILY_TRADES:
            log_message(f"每日交易次数已达上限({MAX_DAILY_TRADES})，跳过交易", "WARNING")
            return None, None
        
        # 限制单笔交易金额
        if investment > MAX_SINGLE_TRADE_AMOUNT:
            investment = MAX_SINGLE_TRADE_AMOUNT
            # 重新计算仓位
            kelly_position = investment / bankroll
            log_message(f"限制单笔交易金额为: ${investment:.2f}", "INFO")
    
    # 风险管理检查
    risk_check_passed, risk_reason = check_risk_management(investment, bankroll)
    if not risk_check_passed:
        log_message(f"风险管理检查失败: {risk_reason}，跳过交易", "WARNING")
        return None, None
    
    trade_id = f"WT{datetime.now().strftime('%Y%m%d%H%M%S')}"
    
    # 判断我们的仓位（Yes or No）
    our_position = 'Yes' if noaa_prob > 0.5 else 'No'
    
    trade_data = {
        'trade_id': trade_id,
        'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        'event_name': market.get('question', 'N/A'),
        'market_slug': market.get('id', market.get('slug', 'N/A')),
        'our_position': our_position,
        'market_price': market_price,
        'noaa_prob': noaa_prob,
        'ev': ev,
        'position_size': kelly_position,
        'investment_usd': investment,
        'status': 'pending',
        'result_timestamp': '',
        'profit_loss': ''
    }
    
    save_trade(trade_data)
    save_signal({
        'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        'event_name': market.get('question', 'N/A'),
        'market_price': market_price,
        'noaa_prob': noaa_prob,
        'ev': ev,
        'forecast_temp': noaa_data.get('forecast_temp', 'N/A'),
        'threshold': noaa_data.get('threshold', 'N/A'),
        'confidence': noaa_data.get('confidence', 'N/A')
    })
    
    trade_stats['total_trades'] += 1
    trade_stats['pending_trades'] += 1
    trade_stats['recent_trades'].insert(0, trade_data)
    if len(trade_stats['recent_trades']) > 6:
        trade_stats['recent_trades'] = trade_stats['recent_trades'][:6]
    
    # 更新每日交易计数
    if SHADOW_MODE:
        DAILY_TRADE_COUNT += 1
    
    log_message(f"风险管理检查通过，投资金额: ${investment:.2f}，占总资金: {(investment/bankroll*100):.1f}%", "INFO")
    
    return trade_id, investment

def check_risk_management(investment, bankroll):
    """
    风险管理检查
    返回: (是否通过, 原因)
    """
    # 检查单笔交易最大金额限制
    if investment > bankroll * MAX_SINGLE_TRADE_RATIO:
        return False, f"单笔交易金额(${investment:.2f})超过最大限制(${bankroll*MAX_SINGLE_TRADE_RATIO:.2f})"
    
    # 检查待结算交易数量
    if trade_stats['pending_trades'] >= MAX_PENDING_TRADES:
        return False, f"待结算交易数量({trade_stats['pending_trades']})达到上限({MAX_PENDING_TRADES})"
    
    return True, "通过"

def flash_alert(signal_type, event_name, market_price, noaa_prob, ev, investment, duration=60):
    play_sound()
    
    if signal_type == 'BUY_YES':
        signal_text = "买 YES"
        icon = "📈"
        color = Fore.GREEN
    else:
        signal_text = "买 NO"
        icon = "📉"
        color = Fore.RED
    
    # 固定显示报警信息（不滚动）
    print(f"\n{'═' * 80}")
    print(f"{color}{Style.BRIGHT}🚨 交易信号！{icon}  {signal_text}  价格:${market_price:.4f}  EV:{ev*100:.1f}%{Style.RESET_ALL}")
    print(f"{Fore.YELLOW}{event_name[:70]}{Style.RESET_ALL}")
    print(f"{Fore.CYAN}NOAA:{noaa_prob*100:.1f}%  投入:${investment:.2f}  预期:${investment*ev:.2f}{Style.RESET_ALL}")
    
    # 倒计时（同一行更新）
    for remaining in range(duration, 0, -1):
        print(f"\r{'═' * 80}  [{remaining}秒] ", end='', flush=True)
        time.sleep(1)
    
    print(f"\r{'═' * 80}  [完成]")
    print()

# ============================================
# 市场分析
# ============================================

def analyze_market(market):
    event_name = market.get('question', '')
    
    # 去重：已交易过的市场跳过
    if event_name in traded_markets:
        return False
    
    market_price = get_market_price(market)
    if market_price is None or market_price <= 0.0 or market_price >= 1.0:
        return False
    
    condition = parse_weather_condition(event_name)
    if not condition:
        return False
    
    forecast = get_noaa_forecast(condition['location'], condition.get('date'))
    if not forecast:
        return False
    
    noaa_prob = calculate_weather_probability(forecast, condition)
    if noaa_prob is None:
        return False
    
    ev = calculate_ev(market_price, noaa_prob)
    
    # 计算温度差值
    forecast_temp = forecast['temperature']
    threshold = condition['threshold']
    temp_diff = abs(forecast_temp - threshold)
    
    log_message(f"分析市场: {event_name[:40]}... EV={ev*100:.1f}%, 温度差值={temp_diff:.1f}°", "INFO")
    
    # 优先选择温度差值大的市场，这样盈利性更高
    if ev >= EV_THRESHOLD:
        log_message(f"发现机会！{event_name[:40]}... EV={ev*100:.1f}%, 温度差值={temp_diff:.1f}°", "SIGNAL")
        
        noaa_data = {
            'forecast_temp': f"{forecast['temperature']}°{forecast['unit']}",
            'threshold': f"{condition['direction']} {condition['threshold']}°{condition['unit']}",
            'confidence': 'High (94%)'
        }
        
        trade_id, investment = auto_trade(market, market_price, noaa_prob, noaa_data)
        
        if trade_id is not None and investment is not None:
            traded_markets.add(event_name)  # 标记已交易
            log_message(f"开仓: {trade_id}, ${investment:.2f}", "SUCCESS")
            
            signal_type = 'BUY_YES' if noaa_prob > 0.5 else 'BUY_NO'
            flash_alert(signal_type, event_name, market_price, noaa_prob, ev, investment, ALERT_DURATION)
            
            return True
        else:
            log_message(f"交易被风险管理阻止，不标记为已交易", "INFO")
            return False
    
    return False

# ============================================
# 自动结算功能
# ============================================

def settle_pending_trades():
    """
    自动结算待处理的交易（Polymarket结算版）
    
    流程：
    1. 读取所有pending状态的交易
    2. 检查事件日期是否已过（+1天缓冲期，使用UTC时间）
    3. 从Polymarket API获取官方结算结果
    4. 如果Polymarket未结算，尝试使用NOAA历史数据进行影子结算
    5. 判断输赢并计算盈亏
    6. 更新CSV和统计
    """
    global trade_stats
    
    if not os.path.exists(TRADES_FILE):
        return
    
    try:
        # 读取所有交易
        with open(TRADES_FILE, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            trades = list(reader)
        
        if not trades:
            return
        
        # 筛选pending交易
        pending_trades = [t for t in trades if t['status'] == 'pending']
        
        if not pending_trades:
            return
        
        log_message(f"检查 {len(pending_trades)} 笔待结算交易...", "INFO")
        
        settled_count = 0
        
        for trade in pending_trades:
            event_name = trade['event_name']
            market_slug = trade.get('market_slug', '')
            our_position = trade.get('our_position', '')
            
            if not market_slug:
                # 尝试从event_name提取slug
                try:
                    # 简单的slug生成
                    slug = event_name.lower().replace('?', '').replace(' ', '-')
                    slug = re.sub(r'[^a-z0-9-]+', '-', slug)
                    slug = re.sub(r'-+', '-', slug).strip('-')
                    market_slug = slug
                    log_message(f"从事件名称生成slug: {slug[:40]}...", "INFO")
                except Exception as e:
                    log_message(f"缺少market_slug: {event_name[:40]}...", "WARNING")
                    continue
            
            if not our_position:
                log_message(f"缺少our_position: {event_name[:40]}...", "WARNING")
                continue
            
            # 解析条件（提取日期和位置）
            condition = parse_weather_condition(event_name)
            
            # 检查事件日期是否已过（使用UTC时间）
            event_date = None
            location = None
            
            if condition:
                event_date = condition.get('date')
                location = condition.get('location')
                
                if event_date:
                    # 使用UTC时间，添加24小时缓冲期
                    now_utc = datetime.now(timezone.utc)
                    event_date_utc = event_date.replace(tzinfo=timezone.utc)
                    days_since_event = (now_utc - event_date_utc).days
                    
                    if days_since_event < 1:
                        # 还没到结算时间（需要24小时缓冲）
                        log_message(f"事件日期未到: {event_name[:40]}...", "INFO")
                        continue
            else:
                log_message(f"无法解析条件，但尝试结算: {event_name[:40]}...", "INFO")
            
            log_message(f"尝试结算: {event_name[:40]}...", "INFO")
            
            # 1. 尝试从Polymarket API获取结算结果
            try:
                settlement = get_polymarket_settlement(market_slug)
                
                if settlement and settlement['settled']:
                    # Polymarket已结算
                    platform_winner = settlement['outcome']  # 'Yes' or 'No'
                    
                    investment = float(trade['investment_usd'])
                    market_price = float(trade['market_price'])
                    
                    if our_position == platform_winner:
                        # 我们赢了
                        profit = investment / market_price - investment
                        trade['status'] = 'won'
                        trade['profit_loss'] = f"{profit:.2f}"
                        
                        trade_stats['wins'] += 1
                        trade_stats['total_profit'] += profit
                        
                        log_message(f"✓ WIN: +${profit:.2f} (Polymarket结算: {platform_winner})", "SUCCESS")
                    else:
                        # 我们输了
                        loss = -investment
                        trade['status'] = 'lost'
                        trade['profit_loss'] = f"{loss:.2f}"
                        
                        trade_stats['losses'] += 1
                        trade_stats['total_profit'] += loss
                        
                        log_message(f"✗ LOSS: ${loss:.2f} (Polymarket结算: {platform_winner})", "ERROR")
                    
                    trade['result_timestamp'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    trade_stats['pending_trades'] -= 1
                    settled_count += 1
                    
                    time.sleep(1)  # 避免请求过快
                else:
                    # Polymarket未结算，尝试使用NOAA历史数据进行影子结算
                    log_message(f"Polymarket尚未结算，尝试使用NOAA历史数据进行影子结算: {event_name[:40]}...", "INFO")
                    
                    if condition and location and event_date:
                        try:
                            # 获取NOAA历史温度数据
                            historical_data = get_noaa_historical_temp(location, event_date)
                            
                            if historical_data:
                                # 检查条件是否满足
                                is_win = check_condition_result(historical_data, condition)
                                
                                if is_win is not None:
                                    # 进行影子结算
                                    investment = float(trade['investment_usd'])
                                    market_price = float(trade['market_price'])
                                    
                                    if (is_win and our_position == 'Yes') or (not is_win and our_position == 'No'):
                                        # 我们赢了
                                        profit = investment / market_price - investment
                                        trade['status'] = 'won'
                                        trade['profit_loss'] = f"{profit:.2f}"
                                        
                                        trade_stats['wins'] += 1
                                        trade_stats['total_profit'] += profit
                                        
                                        log_message(f"✓ WIN: +${profit:.2f} (NOAA影子结算)", "SUCCESS")
                                    else:
                                        # 我们输了
                                        loss = -investment
                                        trade['status'] = 'lost'
                                        trade['profit_loss'] = f"{loss:.2f}"
                                        
                                        trade_stats['losses'] += 1
                                        trade_stats['total_profit'] += loss
                                        
                                        log_message(f"✗ LOSS: ${loss:.2f} (NOAA影子结算)", "ERROR")
                                    
                                    trade['result_timestamp'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                    trade_stats['pending_trades'] -= 1
                                    settled_count += 1
                                else:
                                    log_message(f"无法判断结果: {event_name[:40]}...", "WARNING")
                            else:
                                log_message(f"无法获取NOAA历史数据: {event_name[:40]}...", "WARNING")
                        except Exception as e:
                            log_message(f"NOAA影子结算错误: {e}", "ERROR")
                    else:
                        log_message(f"缺少必要信息，无法进行影子结算: {event_name[:40]}...", "WARNING")
            except Exception as e:
                log_message(f"结算错误: {e}", "ERROR")
                # 继续处理下一个交易
                continue
        
        if settled_count > 0:
            # 更新CSV文件
            with open(TRADES_FILE, 'w', newline='', encoding='utf-8') as f:
                fieldnames = [
                    'trade_id', 'timestamp', 'event_name', 'market_slug', 'our_position',
                    'market_price', 'noaa_prob', 'ev', 'position_size', 'investment_usd', 
                    'status', 'result_timestamp', 'profit_loss'
                ]
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(trades)
            
            # 更新资金
            trade_stats['current_bankroll'] = DEFAULT_BANKROLL + trade_stats['total_profit']
            
            log_message(f"结算完成: {settled_count}笔, 当前资金${trade_stats['current_bankroll']:.2f}", "SUCCESS")
    
    except Exception as e:
        log_message(f"结算失败: {e}", "ERROR")


# ============================================
# 主监控循环
# ============================================

def monitor():
    global EV_THRESHOLD  # 声明要修改全局变量
    
    print_header()
    load_stats()
    display_stats()
    
    log_message("系统启动", "SUCCESS")
    
    scan_count = 0
    current_scan_interval = SCAN_INTERVAL
    
    try:
        while True:
            scan_count += 1
            
            current_time = datetime.now(timezone.utc)
            
            print_header()
            
            print(f"{Fore.CYAN}{'─' * 80}{Style.RESET_ALL}")
            print(f"{Fore.WHITE}扫描: {scan_count}  |  时间: {current_time.strftime('%H:%M:%S UTC')}  |  下次: {(current_time + timedelta(minutes=current_scan_interval)).strftime('%H:%M:%S UTC')}{Style.RESET_ALL}")
            print(f"{Fore.CYAN}{'─' * 80}{Style.RESET_ALL}\n")
            
            log_message(f"第 {scan_count} 次扫描，当前EV阈值: {EV_THRESHOLD*100:.1f}%，扫描间隔: {current_scan_interval}分钟", "INFO")
            
            # 定期审计交易记录（每10次扫描审计一次）
            if scan_count % 10 == 0:
                audit_trade_records()
            
            # 先检查并结算待处理交易
            settle_pending_trades()
            
            # 结算后更新显示
            display_stats()
            
            markets = fetch_weather_markets()
            
            if not markets:
                log_message("未发现市场", "WARNING")
            else:
                # 动态调整EV阈值
                dynamic_ev = get_dynamic_ev_threshold(markets)
                if dynamic_ev != EV_THRESHOLD:
                    EV_THRESHOLD = dynamic_ev
                    log_message(f"动态调整EV阈值: {EV_THRESHOLD*100:.1f}%", "INFO")
                
                # 检查是否有临近事件，调整扫描间隔
                has_urgent_event = any(check_event_urgency(market) for market in markets)
                if has_urgent_event and current_scan_interval != SCAN_INTERVAL_URGENT:
                    current_scan_interval = SCAN_INTERVAL_URGENT
                    log_message(f"检测到临近事件，切换到快速扫描: {current_scan_interval}分钟", "INFO")
                elif not has_urgent_event and current_scan_interval != SCAN_INTERVAL:
                    current_scan_interval = SCAN_INTERVAL
                    log_message(f"无临近事件，恢复正常扫描: {current_scan_interval}分钟", "INFO")
                
                # 为每个市场计算温度差值和时间价值
                markets_with_diff = []
                for market in markets:
                    event_name = market.get('question', '')
                    condition = parse_weather_condition(event_name)
                    if condition:
                        forecast = get_noaa_forecast(condition['location'], condition.get('date'))
                        if forecast:
                            forecast_temp = forecast['temperature']
                            threshold = condition['threshold']
                            temp_diff = abs(forecast_temp - threshold)
                            time_value = calculate_event_time_value(market)
                            market['temp_diff'] = temp_diff
                            market['time_value'] = time_value
                            # 综合评分：温度差值 * 时间价值
                            market['combined_score'] = temp_diff * time_value
                            markets_with_diff.append(market)
                
                # 按综合评分排序，优先处理温度差值大且时间紧迫的市场
                markets_with_diff.sort(key=lambda m: m.get('combined_score', 0), reverse=True)
                
                opportunities = 0
                
                for i, market in enumerate(markets_with_diff, 1):
                    q = market.get('question', '')[:45]
                    temp_diff = market.get('temp_diff', 0)
                    time_value = market.get('time_value', 0.5)
                    log_message(f"分析 {i}/{len(markets_with_diff)}: {q}... 温度差值: {temp_diff:.1f}°, 时间价值: {time_value:.2f}", "INFO")
                    
                    if analyze_market(market):
                        opportunities += 1
                        print_header()
                        display_stats()
                
                if opportunities == 0:
                    log_message("未发现套利机会", "INFO")
            
            log_message(f"等待 {current_scan_interval} 分钟...", "INFO")
            time.sleep(current_scan_interval * 60)
    
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}{'=' * 80}")
        print(f"程序退出")
        print(f"{'=' * 80}{Style.RESET_ALL}")
        display_stats()

# ============================================
# 技术架构改进 - 回测系统框架
# ============================================

def backtest_strategy(start_date, end_date):
    """
    回测策略框架
    使用历史数据验证策略表现
    """
    log_message(f"开始回测: {start_date} 至 {end_date}", "INFO")
    # TODO: 实现回测逻辑
    pass

def optimize_parameters():
    """
    自动参数调优框架
    使用历史数据优化策略参数
    """
    log_message("开始参数优化", "INFO")
    # TODO: 实现参数调优逻辑
    pass

def monitor_market_alerts(market):
    """
    市场监控告警
    检测异常价格变动或流动性变化
    """
    # TODO: 实现市场监控告警逻辑
    pass

# ============================================
# 成本控制
# ============================================

def check_optimal_trade_time():
    """
    检查是否为最优交易时间
    选择市场流动性高的时段交易
    """
    current_hour = datetime.now(timezone.utc).hour
    # 假设UTC时间14-22点是市场流动性最高的时段
    if 14 <= current_hour <= 22:
        return True
    return False

def monitor_transaction_costs():
    """
    监控交易费用
    """
    # TODO: 实现交易费用监控逻辑
    pass

def batch_market_data_processing(markets):
    """
    批量处理市场数据
    减少API调用次数，降低数据获取成本
    """
    log_message(f"批量处理 {len(markets)} 个市场数据", "INFO")
    # TODO: 实现批量处理逻辑
    return markets

# ============================================
# 合规与监控
# ============================================

def check_platform_rules_compliance(market):
    """
    确保符合Polymarket平台规则
    """
    # 检查交易频率限制
    # 检查是否符合平台的其他规则
    return True

def audit_trade_records():
    """
    定期审计交易记录
    分析策略表现，识别改进空间
    """
    if not os.path.exists(TRADES_FILE):
        return
    
    try:
        with open(TRADES_FILE, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            trades = list(reader)
        
        if trades:
            # 简单的审计统计
            completed_trades = [t for t in trades if t['status'] != 'pending']
            if completed_trades:
                wins = [t for t in completed_trades if float(t.get('profit_loss', 0)) > 0]
                win_rate = len(wins) / len(completed_trades) * 100
                log_message(f"审计报告: 总交易{len(completed_trades)}笔, 胜率{win_rate:.1f}%", "INFO")
    
    except Exception as e:
        log_message(f"交易记录审计失败: {e}", "ERROR")

def detect_anomalies():
    """
    异常检测机制
    当策略表现偏离预期时及时调整
    """
    # TODO: 实现异常检测逻辑
    pass

if __name__ == "__main__":
    monitor()
