#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
天气数据源模块 - NOAA预测 + Polymarket结算
作者：Ln老大的AI助手
版本：v5.0 Polymarket结算版
日期：2026-03-10
"""

import requests
import json
import re
from datetime import datetime, timedelta
from colorama import Fore, Style
import time

# ============================================
# 城市坐标数据库（美国主要城市）
# ============================================

CITY_COORDINATES = {
    # 德克萨斯州
    'Dallas': (32.7767, -96.7970),
    'Houston': (29.7604, -95.3698),
    'Austin': (30.2672, -97.7431),
    'San Antonio': (29.4241, -98.4936),
    
    # 加利福尼亚州
    'Los Angeles': (34.0522, -118.2437),
    'San Francisco': (37.7749, -122.4194),
    'San Diego': (32.7157, -117.1611),
    'Sacramento': (38.5816, -121.4944),
    
    # 纽约州
    'New York': (40.7128, -74.0060),
    'Buffalo': (42.8864, -78.8784),
    
    # 伊利诺伊州
    'Chicago': (41.8781, -87.6298),
    
    # 亚利桑那州
    'Phoenix': (33.4484, -112.0740),
    
    # 宾夕法尼亚州
    'Philadelphia': (39.9526, -75.1652),
    
    # 佐治亚州
    'Atlanta': (33.7490, -84.3880),
    
    # 华盛顿州
    'Seattle': (47.6062, -122.3321),
    
    # 佛罗里达州
    'Miami': (25.7617, -80.1918),
    'Tampa': (27.9506, -82.4572),
    'Orlando': (28.5383, -81.3792),
    
    # 马萨诸塞州
    'Boston': (42.3601, -71.0589),
    
    # 科罗拉多州
    'Denver': (39.7392, -104.9903),
    
    # 内华达州
    'Las Vegas': (36.1699, -115.1398),
    
    # 俄勒冈州
    'Portland': (45.5152, -122.6784),
    
    # 密歇根州
    'Detroit': (42.3314, -83.0458),
    
    # 明尼苏达州
    'Minneapolis': (44.9778, -93.2650),
    
    # 路易斯安那州
    'New Orleans': (29.9511, -90.0715),
}

# ============================================
# NOAA气象站ID映射（用于历史数据查询）
# ============================================

CITY_STATION_IDS = {
    'Dallas': 'KDFW',
    'Houston': 'KIAH',
    'Austin': 'KAUS',
    'San Antonio': 'KSAT',
    'Los Angeles': 'KLAX',
    'San Francisco': 'KSFO',
    'San Diego': 'KSAN',
    'Sacramento': 'KSAC',
    'New York': 'KJFK',
    'Buffalo': 'KBUF',
    'Chicago': 'KORD',
    'Phoenix': 'KPHX',
    'Philadelphia': 'KPHL',
    'Atlanta': 'KATL',
    'Seattle': 'KSEA',
    'Miami': 'KMIA',
    'Tampa': 'KTPA',
    'Orlando': 'KMCO',
    'Boston': 'KBOS',
    'Denver': 'KDEN',
    'Las Vegas': 'KLAS',
    'Portland': 'KPDX',
    'Detroit': 'KDTW',
    'Minneapolis': 'KMSP',
    'New Orleans': 'KMSY',
}

# ============================================
# 天气关键词和条件类型
# ============================================

WEATHER_KEYWORDS = [
    'temperature', 'temp', 'rain', 'snow', 'humidity', 'weather',
    'forecast', 'celsius', 'fahrenheit', 'precipitation',
    'storm', 'hurricane', 'wind', 'sunny', 'cloudy', 'degrees',
    '°f', '°c', 'high', 'low', 'freeze', 'freezing'
]

CONDITION_TYPES = {
    'temperature': ['temperature', 'temp', '°f', '°c', 'degrees', 'fahrenheit', 'celsius', 'high', 'low', 'freeze', 'freezing'],
    'precipitation': ['rain', 'snow', 'precipitation', 'storm'],
    'humidity': ['humidity', 'humid'],
    'wind': ['wind', 'gust', 'breeze'],
}

# ============================================
# 工具函数
# ============================================

def is_weather_market(market_question):
    """
    判断是否为天气市场
    
    参数：
        market_question: 市场问题文本
    
    返回：
        True/False
    """
    question_lower = market_question.lower()
    
    # 排除非天气市场（体育、政治等）
    exclude_keywords = [
        'hurricanes win', 'hurricanes make', 'hurricanes reach',  # NHL球队
        'carolina hurricanes', 'miami hurricanes',  # 球队名称
        'nhl', 'nba', 'nfl', 'mlb', 'playoff', 'championship',  # 体育
        'election', 'president', 'senate', 'congress',  # 政治
        'ceasefire', 'war', 'conflict', 'treaty',  # 地缘政治
        'stock', 'bitcoin', 'crypto', 'price will',  # 金融
    ]
    
    for exclude in exclude_keywords:
        if exclude in question_lower:
            return False
    
    # 必须包含温度相关关键词（更严格）
    temperature_keywords = [
        'temperature', 'temp', '°f', '°c', 'degrees', 'fahrenheit', 'celsius',
        'high', 'low', 'freeze', 'freezing', 'warm', 'cold', 'hot'
    ]
    
    has_temp = any(keyword in question_lower for keyword in temperature_keywords)
    
    # 必须包含城市名称
    has_city = extract_location(market_question) is not None
    
    # 天气市场必须同时满足：有温度关键词 + 有城市名称
    return has_temp and has_city


def extract_location(market_question):
    """
    从市场问题中提取城市名称
    
    参数：
        market_question: 市场问题文本
    
    返回：
        城市名称 (str) 或 None
    """
    question_lower = market_question.lower()
    
    # 按城市名称长度排序（优先匹配长名称，避免 "New York" 被识别为 "New"）
    sorted_cities = sorted(CITY_COORDINATES.keys(), key=len, reverse=True)
    
    for city in sorted_cities:
        if city.lower() in question_lower:
            return city
    
    return None


def extract_condition_type(market_question):
    """
    提取天气条件类型
    
    参数：
        market_question: 市场问题文本
    
    返回：
        条件类型 (str): 'temperature', 'precipitation', 'humidity', 'wind' 或 None
    """
    question_lower = market_question.lower()
    
    for condition_type, keywords in CONDITION_TYPES.items():
        for keyword in keywords:
            if keyword in question_lower:
                return condition_type
    
    return None


def extract_temperature_threshold(market_question):
    """
    提取温度阈值和单位
    
    参数：
        market_question: 市场问题文本
    
    返回：
        {'threshold': int, 'unit': 'F'/'C', 'direction': 'below'/'above'} 或 None
    """
    # 匹配温度模式：40°F, 40 degrees, 40F, 40 F
    patterns = [
        r'(\d+)\s*°\s*([FC])',  # 40°F
        r'(\d+)\s*degrees?\s*([FC])',  # 40 degrees F
        r'(\d+)\s*([FC])\b',  # 40F
    ]
    
    for pattern in patterns:
        match = re.search(pattern, market_question, re.IGNORECASE)
        if match:
            threshold = int(match.group(1))
            unit = match.group(2).upper()
            
            # 提取方向
            question_lower = market_question.lower()
            
            if any(word in question_lower for word in ['below', 'under', 'less than', 'lower than', 'drop below', 'fall below']):
                direction = 'below'
            elif any(word in question_lower for word in ['above', 'over', 'more than', 'higher than', 'exceed', 'rise above']):
                direction = 'above'
            else:
                # 默认：如果问题包含 "high"，则为above；包含 "low"，则为below
                if 'high' in question_lower:
                    direction = 'above'
                elif 'low' in question_lower:
                    direction = 'below'
                else:
                    direction = None
            
            return {
                'threshold': threshold,
                'unit': unit,
                'direction': direction
            }
    
    return None


def extract_date(market_question):
    """
    提取日期信息
    
    参数：
        market_question: 市场问题文本
    
    返回：
        datetime对象 或 None
    """
    # 匹配日期模式
    patterns = [
        # March 15, 2026
        (r'(\w+)\s+(\d{1,2}),?\s+(\d{4})', lambda m: datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", "%B %d %Y")),
        # 3/15/2026
        (r'(\d{1,2})/(\d{1,2})/(\d{4})', lambda m: datetime.strptime(f"{m.group(1)}/{m.group(2)}/{m.group(3)}", "%m/%d/%Y")),
        # 2026-03-15
        (r'(\d{4})-(\d{2})-(\d{2})', lambda m: datetime.strptime(f"{m.group(1)}-{m.group(2)}-{m.group(3)}", "%Y-%m-%d")),
        # March 15 (without year - use current year)
        (r'on\s+(\w+)\s+(\d{1,2})\??', lambda m: datetime.strptime(f"{m.group(1)} {m.group(2)} {datetime.now().year}", "%B %d %Y")),
    ]
    
    for pattern, parser in patterns:
        match = re.search(pattern, market_question)
        if match:
            try:
                return parser(match)
            except ValueError:
                continue
    
    # 如果没有明确日期，检查相对时间词
    question_lower = market_question.lower()
    
    if 'today' in question_lower:
        return datetime.now()
    elif 'tomorrow' in question_lower:
        return datetime.now() + timedelta(days=1)
    elif 'this week' in question_lower:
        return datetime.now() + timedelta(days=3)
    
    return None


def parse_weather_condition(market_question):
    """
    完整解析天气市场条件
    
    参数：
        market_question: 市场问题文本
    
    返回：
        {
            'location': str,
            'condition_type': str,
            'threshold': int,
            'unit': str,
            'direction': str,
            'date': datetime,
            'original_question': str
        } 或 None
    """
    result = {}
    
    # 保存原始问题
    result['original_question'] = market_question
    
    # 1. 提取地点
    location = extract_location(market_question)
    if not location:
        return None
    result['location'] = location
    
    # 2. 提取条件类型
    condition_type = extract_condition_type(market_question)
    if not condition_type:
        return None
    result['condition_type'] = condition_type
    
    # 3. 如果是温度类型，提取阈值
    if condition_type == 'temperature':
        temp_info = extract_temperature_threshold(market_question)
        if not temp_info:
            return None
        result.update(temp_info)
    
    # 4. 提取日期
    date = extract_date(market_question)
    result['date'] = date  # 可以为None
    
    return result


# ============================================
# NOAA API 交互
# ============================================

def get_noaa_forecast(location, target_date=None):
    """
    从NOAA获取天气预测
    
    参数：
        location: 城市名称
        target_date: 目标日期（datetime对象），None表示最近预测
    
    返回：
        {
            'temperature': int,
            'unit': 'F',
            'period_name': str,
            'detailed_forecast': str,
            'start_time': str,
            'end_time': str
        } 或 None
    """
    if location not in CITY_COORDINATES:
        print(f"{Fore.RED}不支持的城市: {location}{Style.RESET_ALL}")
        return None
    
    lat, lon = CITY_COORDINATES[location]
    
    try:
        # Step 1: 获取预测点URL
        points_url = f"https://api.weather.gov/points/{lat},{lon}"
        headers = {
            'User-Agent': 'WeatherBot/1.0',
            'Accept': 'application/geo+json'
        }
        
        response = requests.get(points_url, headers=headers, timeout=15)
        response.raise_for_status()
        
        points_data = response.json()
        forecast_url = points_data['properties']['forecast']
        
        # 添加延迟，避免请求过快
        time.sleep(0.5)
        
        # Step 2: 获取预测数据
        forecast_response = requests.get(forecast_url, headers=headers, timeout=15)
        forecast_response.raise_for_status()
        
        forecast_data = forecast_response.json()
        periods = forecast_data['properties']['periods']
        
        if not periods:
            return None
        
        # Step 3: 选择合适的预测期
        if target_date is None:
            # 返回第一个预测期（最近的）
            period = periods[0]
        else:
            # 查找匹配目标日期的预测期
            target_period = None
            for period in periods:
                start_time = datetime.fromisoformat(period['startTime'].replace('Z', '+00:00'))
                end_time = datetime.fromisoformat(period['endTime'].replace('Z', '+00:00'))
                
                # 检查目标日期是否在这个预测期内
                if start_time.date() <= target_date.date() <= end_time.date():
                    target_period = period
                    break
            
            if target_period is None:
                # 如果没找到精确匹配，返回最接近的
                period = periods[0]
            else:
                period = target_period
        
        # Step 4: 提取数据
        return {
            'temperature': period['temperature'],
            'unit': period['temperatureUnit'],
            'period_name': period['name'],
            'detailed_forecast': period['detailedForecast'],
            'start_time': period['startTime'],
            'end_time': period['endTime'],
            'short_forecast': period.get('shortForecast', ''),
            'wind_speed': period.get('windSpeed', ''),
            'wind_direction': period.get('windDirection', '')
        }
    
    except requests.exceptions.RequestException as e:
        print(f"{Fore.RED}NOAA API请求失败: {e}{Style.RESET_ALL}")
        return None
    except KeyError as e:
        print(f"{Fore.RED}NOAA数据解析失败: 缺少字段 {e}{Style.RESET_ALL}")
        return None
    except Exception as e:
        print(f"{Fore.RED}NOAA数据处理失败: {e}{Style.RESET_ALL}")
        return None


# ============================================
# OpenWeatherMap API 交互（备用数据源）
# ============================================

def get_openweather_forecast(location, api_key, target_date=None):
    """
    从OpenWeatherMap获取天气预测（备用数据源）
    
    参数：
        location: 城市名称
        api_key: OpenWeatherMap API密钥
        target_date: 目标日期（datetime对象）
    
    返回：
        与NOAA相同格式的数据 或 None
    """
    if not api_key or api_key == 'YOUR_OPENWEATHER_API_KEY':
        return None
    
    if location not in CITY_COORDINATES:
        return None
    
    lat, lon = CITY_COORDINATES[location]
    
    try:
        # 使用5天预测API
        url = "https://api.openweathermap.org/data/2.5/forecast"
        params = {
            'lat': lat,
            'lon': lon,
            'appid': api_key,
            'units': 'imperial',  # 华氏度
            'cnt': 40  # 5天，每3小时一个数据点
        }
        
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        
        data = response.json()
        forecasts = data['list']
        
        if not forecasts:
            return None
        
        # 选择合适的预测
        if target_date is None:
            forecast = forecasts[0]
        else:
            # 查找最接近目标日期的预测
            target_forecast = None
            min_diff = float('inf')
            
            for forecast in forecasts:
                forecast_time = datetime.fromtimestamp(forecast['dt'])
                diff = abs((forecast_time.date() - target_date.date()).days)
                
                if diff < min_diff:
                    min_diff = diff
                    target_forecast = forecast
            
            forecast = target_forecast
        
        # 转换为统一格式
        return {
            'temperature': int(forecast['main']['temp']),
            'unit': 'F',
            'period_name': datetime.fromtimestamp(forecast['dt']).strftime('%A %I%p'),
            'detailed_forecast': forecast['weather'][0]['description'],
            'start_time': datetime.fromtimestamp(forecast['dt']).isoformat(),
            'end_time': (datetime.fromtimestamp(forecast['dt']) + timedelta(hours=3)).isoformat(),
            'short_forecast': forecast['weather'][0]['main'],
            'wind_speed': f"{forecast['wind']['speed']} mph",
            'wind_direction': ''
        }
    
    except Exception as e:
        print(f"{Fore.YELLOW}⚠️ OpenWeatherMap API失败: {e}{Style.RESET_ALL}")
        return None


# ============================================
# 概率计算
# ============================================

def calculate_weather_probability(forecast, condition):
    """
    根据天气预测计算事件发生概率
    
    参数：
        forecast: 天气预测数据（来自NOAA或OpenWeatherMap）
        condition: 解析后的条件（来自parse_weather_condition）
    
    返回：
        概率值 (float) 或 None
    """
    if not forecast or not condition:
        return None
    
    # 只处理温度类型
    if condition['condition_type'] != 'temperature':
        return None
    
    # 提取预测温度
    forecast_temp = forecast['temperature']
    forecast_unit = forecast['unit']
    
    # 提取条件
    threshold = condition['threshold']
    unit = condition['unit']
    direction = condition.get('direction')
    
    if not direction:
        return None
    
    # 单位转换
    if forecast_unit != unit:
        if forecast_unit == 'F' and unit == 'C':
            forecast_temp = (forecast_temp - 32) * 5 / 9
        elif forecast_unit == 'C' and unit == 'F':
            forecast_temp = forecast_temp * 9 / 5 + 32
    
    # 计算温度差距
    temp_diff = forecast_temp - threshold
    
    # 基础概率（NOAA准确率93-95%）
    base_accuracy = 0.94
    
    # 根据方向和温度差距计算概率
    if direction == 'below':
        if forecast_temp < threshold:
            # 预测会低于阈值
            if abs(temp_diff) >= 10:
                # 差距>=10度，概率95%
                probability = 0.95
            elif abs(temp_diff) >= 5:
                # 差距>=5度，概率94%
                probability = 0.94
            else:
                # 差距<5度，边界情况，概率90%
                probability = 0.90
        else:
            # 预测不会低于阈值
            if abs(temp_diff) >= 10:
                probability = 0.05
            elif abs(temp_diff) >= 5:
                probability = 0.06
            else:
                probability = 0.10
    
    elif direction == 'above':
        if forecast_temp > threshold:
            # 预测会高于阈值
            if abs(temp_diff) >= 10:
                probability = 0.95
            elif abs(temp_diff) >= 5:
                probability = 0.94
            else:
                probability = 0.90
        else:
            # 预测不会高于阈值
            if abs(temp_diff) >= 10:
                probability = 0.05
            elif abs(temp_diff) >= 5:
                probability = 0.06
            else:
                probability = 0.10
    
    else:
        return None
    
    return probability


# ============================================
# 主接口函数
# ============================================

def get_weather_probability(market, config):
    """
    获取天气市场的真实概率（主接口）
    
    参数：
        market: Polymarket市场数据
        config: 配置字典
    
    返回：
        {
            'source': 'NOAA Weather Service',
            'probability': float,
            'forecast_temp': str,
            'threshold': str,
            'confidence': str
        } 或 None
    """
    event_name = market.get('question', '')
    
    # 1. 判断是否为天气市场
    if not is_weather_market(event_name):
        return None
    
    print(f"\n{Fore.CYAN}{'─' * 60}")
    print(f"🌤️  检测到天气市场")
    print(f"{'─' * 60}{Style.RESET_ALL}")
    
    # 2. 解析天气条件
    condition = parse_weather_condition(event_name)
    
    if not condition:
        print(f"{Fore.YELLOW}⚠️  无法解析天气条件{Style.RESET_ALL}")
        return None
    
    print(f"{Fore.CYAN}📍 地点: {condition['location']}{Style.RESET_ALL}")
    print(f"{Fore.CYAN}🌡️  条件: {condition['condition_type']}{Style.RESET_ALL}")
    
    if condition['condition_type'] == 'temperature':
        print(f"{Fore.CYAN}🎯 阈值: {condition['direction']} {condition['threshold']}°{condition['unit']}{Style.RESET_ALL}")
    
    if condition.get('date'):
        print(f"{Fore.CYAN}📅 日期: {condition['date'].strftime('%Y-%m-%d')}{Style.RESET_ALL}")
    
    # 3. 获取NOAA预测
    print(f"{Fore.CYAN}📡 正在从NOAA获取天气预测...{Style.RESET_ALL}")
    
    forecast = get_noaa_forecast(condition['location'], condition.get('date'))
    
    if not forecast:
        print(f"{Fore.YELLOW}⚠️  NOAA数据获取失败，尝试备用数据源...{Style.RESET_ALL}")
        
        # 尝试OpenWeatherMap备用数据源
        openweather_key = config.get('data_sources', {}).get('openweather_api_key', '')
        forecast = get_openweather_forecast(condition['location'], openweather_key, condition.get('date'))
        
        if not forecast:
            print(f"{Fore.RED}所有天气数据源均失败{Style.RESET_ALL}")
            return None
        else:
            data_source = 'OpenWeatherMap'
    else:
        data_source = 'NOAA Weather Service'
    
    print(f"{Fore.GREEN}✓ {data_source}预测: {forecast['temperature']}°{forecast['unit']}{Style.RESET_ALL}")
    print(f"{Fore.GREEN}✓ 预测期: {forecast['period_name']}{Style.RESET_ALL}")
    
    # 4. 计算概率
    probability = calculate_weather_probability(forecast, condition)
    
    if probability is None:
        print(f"{Fore.YELLOW}⚠️  无法计算概率{Style.RESET_ALL}")
        return None
    
    print(f"{Fore.GREEN}✓ 计算出事件发生概率: {probability:.4f} ({probability*100:.2f}%){Style.RESET_ALL}")
    
    # 5. 计算置信度
    temp_diff = abs(forecast['temperature'] - condition['threshold'])
    if temp_diff >= 10:
        confidence = 'Very High (95%)'
    elif temp_diff >= 5:
        confidence = 'High (94%)'
    else:
        confidence = 'Medium (90%)'
    
    return {
        'source': data_source,
        'probability': probability,
        'forecast_temp': f"{forecast['temperature']}°{forecast['unit']}",
        'threshold': f"{condition['direction']} {condition['threshold']}°{condition['unit']}",
        'confidence': confidence,
        'period': forecast['period_name'],
        'detailed_forecast': forecast.get('detailed_forecast', '')
    }


# ============================================
# 历史数据获取（用于结算）
# ============================================

def get_noaa_historical_temp(location, target_date):
    """
    从NOAA获取历史实际温度
    
    参数：
        location: 城市名称
        target_date: 目标日期（datetime对象）
    
    返回：
        {
            'max_temp': int,  # 最高温度
            'min_temp': int,  # 最低温度
            'unit': 'F'
        } 或 None
    """
    if location not in CITY_STATION_IDS:
        print(f"{Fore.RED}不支持的城市: {location}{Style.RESET_ALL}")
        return None
    
    station_id = CITY_STATION_IDS[location]
    lat, lon = CITY_COORDINATES[location]
    
    try:
        # 使用NOAA observations API获取历史数据
        # Step 1: 获取气象站URL
        points_url = f"https://api.weather.gov/points/{lat},{lon}"
        headers = {
            'User-Agent': 'WeatherBot/1.0',
            'Accept': 'application/geo+json'
        }
        
        response = requests.get(points_url, headers=headers, timeout=15)
        response.raise_for_status()
        
        points_data = response.json()
        observation_stations_url = points_data['properties']['observationStations']
        
        time.sleep(0.5)
        
        # Step 2: 获取气象站列表
        stations_response = requests.get(observation_stations_url, headers=headers, timeout=15)
        stations_response.raise_for_status()
        
        stations_data = stations_response.json()
        stations = stations_data.get('features', [])
        
        if not stations:
            print(f"{Fore.YELLOW}⚠️ 未找到气象站{Style.RESET_ALL}")
            return None
        
        # 使用第一个气象站
        station_url = stations[0]['id']
        
        time.sleep(0.5)
        
        # Step 3: 获取观测数据
        # 查询目标日期的观测数据（查询24小时范围）
        start_time = target_date.replace(hour=0, minute=0, second=0)
        end_time = start_time + timedelta(days=1)
        
        observations_url = f"{station_url}/observations"
        params = {
            'start': start_time.isoformat() + 'Z',
            'end': end_time.isoformat() + 'Z'
        }
        
        obs_response = requests.get(observations_url, headers=headers, params=params, timeout=15)
        obs_response.raise_for_status()
        
        obs_data = obs_response.json()
        observations = obs_data.get('features', [])
        
        if not observations:
            print(f"{Fore.YELLOW}⚠️ 未找到观测数据{Style.RESET_ALL}")
            return None
        
        # 提取所有温度值
        temps = []
        for obs in observations:
            props = obs.get('properties', {})
            temp_c = props.get('temperature', {}).get('value')
            
            if temp_c is not None:
                # 转换为华氏度
                temp_f = temp_c * 9 / 5 + 32
                temps.append(temp_f)
        
        if not temps:
            print(f"{Fore.YELLOW}⚠️ 未找到有效温度数据{Style.RESET_ALL}")
            return None
        
        # 计算最高和最低温度
        max_temp = int(max(temps))
        min_temp = int(min(temps))
        
        print(f"{Fore.GREEN}✓ 历史数据: {location} {target_date.strftime('%Y-%m-%d')} 最高{max_temp}°F 最低{min_temp}°F{Style.RESET_ALL}")
        
        return {
            'max_temp': max_temp,
            'min_temp': min_temp,
            'unit': 'F'
        }
    
    except requests.exceptions.RequestException as e:
        print(f"{Fore.RED}NOAA历史数据请求失败: {e}{Style.RESET_ALL}")
        return None
    except KeyError as e:
        print(f"{Fore.RED}NOAA历史数据解析失败: 缺少字段 {e}{Style.RESET_ALL}")
        return None
    except Exception as e:
        print(f"{Fore.RED}NOAA历史数据处理失败: {e}{Style.RESET_ALL}")
        return None


def check_condition_result(historical_data, condition):
    """
    根据历史数据检查条件是否满足
    
    参数：
        historical_data: 历史温度数据
        condition: 解析后的条件
    
    返回：
        True (条件满足) / False (条件不满足) / None (无法判断)
    """
    if not historical_data or not condition:
        return None
    
    if condition['condition_type'] != 'temperature':
        return None
    
    threshold = condition['threshold']
    unit = condition['unit']
    direction = condition.get('direction')
    
    if not direction:
        return None
    
    # 判断是否使用最高或最低温度
    question_lower = condition.get('original_question', '').lower()
    if 'low' in question_lower or 'minimum' in question_lower:
        actual_temp = historical_data['min_temp']
    elif 'high' in question_lower or 'maximum' in question_lower or 'highest' in question_lower:
        actual_temp = historical_data['max_temp']
    
    # 单位转换
    if historical_data['unit'] != unit:
        if historical_data['unit'] == 'F' and unit == 'C':
            actual_temp = (actual_temp - 32) * 5 / 9
        elif historical_data['unit'] == 'C' and unit == 'F':
            actual_temp = actual_temp * 9 / 5 + 32
    
    # 判断条件
    if direction == 'below':
        return actual_temp <= threshold
    elif direction == 'above':
        return actual_temp >= threshold
    else:
        return None


# ============================================
# Polymarket结算数据获取（v5.0新增）
# ============================================

def get_polymarket_settlement(market_slug_or_id):
    """
    从Polymarket API获取市场结算结果
    
    参数：
        market_slug_or_id: 市场slug或ID
    
    返回：
        {
            'settled': True/False,
            'outcome': 'Yes'/'No'/None,
            'settlement_time': str
        } 或 None
    """
    if not market_slug_or_id:
        return None
    
    try:
        # 尝试通过slug查询
        url = "https://gamma-api.polymarket.com/events"
        params = {'slug': market_slug_or_id}
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        response = requests.get(url, params=params, headers=headers, timeout=10)
        response.raise_for_status()
        
        events = response.json()
        if events:
            event = events[0]
            
            # 检查事件状态
            status = event.get('status', 'OPEN')
            if status == 'RESOLVED':
                # 获取结算结果
                markets = event.get('markets', [])
                if markets:
                    # 找到YES结果
                    for market in markets:
                        outcomes = market.get('outcomes', [])
                        for outcome in outcomes:
                            if outcome.get('name', '').upper() == 'YES':
                                if outcome.get('result'):
                                    return {
                                        'settled': True,
                                        'outcome': 'Yes',
                                        'settlement_time': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                    }
                                else:
                                    return {
                                        'settled': True,
                                        'outcome': 'No',
                                        'settlement_time': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                    }

    except Exception as e:
        # 不显示详细错误，避免日志混乱
        pass
    
    try:
        # 尝试通过ID查询（markets API）
        url = f"https://gamma-api.polymarket.com/markets/{market_slug_or_id}"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        
        market = response.json()
        if market:
            # 检查市场状态
            status = market.get('status', 'OPEN')
            if status == 'RESOLVED':
                # 获取结算结果
                outcome = market.get('outcome')
                if outcome is not None:
                    return {
                        'settled': True,
                        'outcome': outcome,
                        'settlement_time': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    }

    except Exception as e:
        # 不显示详细错误，避免日志混乱
        pass

    # API失败，尝试网页爬虫
    try:
        url = f"https://polymarket.com/event/{market_slug_or_id}"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # 查找结算结果
        # 方法1：查找result类
        result_elements = soup.find_all(class_=re.compile(r'result|resolved'))
        for element in result_elements:
            text = element.get_text().lower()
            if 'yes' in text and 'won' in text:
                return {
                    'settled': True,
                    'outcome': 'Yes',
                    'settlement_time': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                }
            elif 'no' in text and 'won' in text:
                return {
                    'settled': True,
                    'outcome': 'No',
                    'settlement_time': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                }
        
        # 方法2：查找包含"Yes"或"No"的元素
        yes_elements = soup.find_all(string=re.compile(r'Yes.*Won|Won.*Yes', re.IGNORECASE))
        if yes_elements:
            return {
                'settled': True,
                'outcome': 'Yes',
                'settlement_time': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
        
        no_elements = soup.find_all(string=re.compile(r'No.*Won|Won.*No', re.IGNORECASE))
        if no_elements:
            return {
                'settled': True,
                'outcome': 'No',
                'settlement_time': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }

    except Exception as e:
        # 不显示详细错误，避免日志混乱
        pass

    return {
        'settled': False,
        'outcome': None,
        'settlement_time': None
    }


# ============================================
# 测试代码
# ============================================

if __name__ == "__main__":
    print("=" * 60)
    print("天气数据源模块 - 自测")
    print("=" * 60)
    
    # 测试1: 天气市场识别
    print("\n【测试1】天气市场识别")
    test_questions = [
        "Will Dallas temperature be below 40°F on March 15?",
        "Will it rain in Seattle tomorrow?",
        "Will Trump win the 2024 election?",
        "Will the Lakers win tonight?"
    ]
    
    for q in test_questions:
        result = is_weather_market(q)
        print(f"  {q}")
        print(f"  → {'✓ 天气市场' if result else '✗ 非天气市场'}")
    
    # 测试2: 条件解析
    print("\n【测试2】条件解析")
    weather_questions = [
        "Will Dallas temperature be below 40°F on March 15?",
        "Will New York high temperature exceed 85°F tomorrow?",
        "Will Chicago temperature drop below freezing tonight?"
    ]
    
    for q in weather_questions:
        condition = parse_weather_condition(q)
        print(f"  问题: {q}")
        if condition:
            print(f"  → 地点: {condition['location']}")
            print(f"  → 类型: {condition['condition_type']}")
            if 'threshold' in condition:
                print(f"  → 阈值: {condition['direction']} {condition['threshold']}°{condition['unit']}")
        else:
            print(f"  → 解析失败")
    
    # 测试3: NOAA数据获取
    print("\n【测试3】NOAA数据获取")
    test_cities = ['Dallas', 'New York', 'Chicago']
    
    for city in test_cities:
        print(f"\n  城市: {city}")
        forecast = get_noaa_forecast(city)
        if forecast:
            print(f"  ✓ 温度: {forecast['temperature']}°{forecast['unit']}")
            print(f"  ✓ 预测期: {forecast['period_name']}")
            print(f"  ✓ 简述: {forecast['short_forecast']}")
        else:
            print(f"  ✗ 获取失败")
        
        time.sleep(1)  # 避免请求过快
    
    print("\n" + "=" * 60)
    print("✓ 自测完成")
    print("=" * 60)
