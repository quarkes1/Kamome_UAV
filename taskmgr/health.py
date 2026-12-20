"""Short, read-only health sample. No MAVLink transmissions or image storage."""
import concurrent.futures
import glob
import http.client
import json
import os
import subprocess
import time

os.environ['MAVLINK20'] = '1'


def row(state, detail):
    return dict(state=state, detail=detail)


def camera():
    client = http.client.HTTPConnection('127.0.0.1', 8766, timeout=1)
    try:
        client.request('GET', '/stream.mjpg')
        stream = client.getresponse()
        if stream.status != 200:
            return row('warn', '无图像')
        for _ in range(2):
            if stream.readline(32).strip() != b'--frame':
                return row('warn', '帧中断')
            size = int(http.client.parse_headers(stream)['Content-Length'])
            if not 0 < size < 8000000:
                return row('warn', '帧长度异常')
            data = stream.read(size)
            if not (data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9')):
                return row('warn', 'JPEG 不完整')
            stream.read(2)
        return row('ok', '连续收到 JPEG')
    except Exception:
        return row('warn', '图像流不可用')
    finally:
        client.close()


def flight():
    from pymavlink import mavutil
    ports = glob.glob('/dev/serial/by-id/*NxtPX4*')
    if len(ports) != 1:
        return {'PX4': row('warn', '未识别唯一飞控')}
    if subprocess.run(['fuser', '-s', ports[0]]).returncode != 1:
        return {'PX4': row('busy', '串口占用，跳过采样')}
    c = mavutil.mavlink_connection(ports[0], baud=115200)
    last = {}
    seen = {}
    try:
        c.port.exclusive = True
        start = time.monotonic()
        while time.monotonic() - start < 2.5:
            x = c.recv_match(blocking=True, timeout=.1)
            if x is None or (x.get_srcSystem(), x.get_srcComponent()) != (1, 1):
                continue
            key = x.get_type()
            if key == 'DISTANCE_SENSOR' and x.orientation != 25:
                continue
            last[key] = x
            seen[key] = time.monotonic()
    finally:
        c.close()
    out = {}
    def put(name, key, render, age=0.8):
        x = last.get(key)
        if x is None or time.monotonic() - seen[key] > age:
            out[name] = row('warn', '未收到新数据')
        else:
            out[name] = render(x)

    def battery(x):
        mv = x.voltages[0]
        if not 0 < mv < 65535:
            return row('warn', '无有效电压')
        return row('warn' if mv <= 22200 else 'ok', f'{mv/1000:.2f} V')

    def rc(x):
        valid = x.chancount >= 9 and all(800 <= getattr(x, f'chan{i}_raw') <= 2200 for i in range(1,10))
        return row('ok' if valid else 'warn', f'{x.chancount} 路 · ' + ('通道有值' if valid else '通道无效'))

    put('PX4', 'HEARTBEAT', lambda x: row('warn' if x.base_mode & 128 else 'ok',
        ('已解锁' if x.base_mode & 128 else '已上锁') + ' · ' +
        {2:'Altitude', 6:'Offboard'}.get(x.custom_mode >> 16, mavutil.mode_string_v10(x))), 1.6)
    put('飞控 IMU', 'HIGHRES_IMU', lambda x: row('ok', f'Z {x.zacc:.2f} m/s²'))
    put('姿态', 'ATTITUDE', lambda x: row('ok', f'横滚 {x.roll*57.296:.1f}° · 俯仰 {x.pitch*57.296:.1f}°'))
    put('气压计', 'SCALED_PRESSURE', lambda x: row('ok', f'{x.press_abs:.1f} hPa'), 1.6)
    put('ELRS', 'RC_CHANNELS', rc, .3)
    put('电池', 'BATTERY_STATUS', battery, 2.6)
    put('下视 ToF', 'DISTANCE_SENSOR', lambda x: row('ok' if x.min_distance < x.current_distance <= x.max_distance else 'warn', f'{x.current_distance} cm'))
    put('电机指令', 'SERVO_OUTPUT_RAW', lambda x: row('info', ' / '.join(str(getattr(x,f'servo{i}_raw')) for i in range(5,9))+' µs'))
    return out


if __name__ == '__main__':
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        frame = pool.submit(camera)
        try:
            rows = flight()
        except Exception as exc:
            rows = {'PX4': row('warn', '读取失败 · '+type(exc).__name__)}
        rows['K230'] = frame.result()
    synced = os.path.exists('/run/systemd/timesync/synchronized')
    rows['Jetson'] = row('ok', f'运行 {time.monotonic()/60:.1f} 分钟 · 负载 {os.getloadavg()[0]:.2f}')
    host_sync = os.path.exists('/run/kamome-host-clock')
    source = 'NTP 已同步' if synced else ('USB 已校时' if host_sync else '未确认同步')
    rows['系统时间'] = row('ok' if synced or host_sync else 'warn',
                       time.strftime('%Y-%m-%d %H:%M:%S') + ' · ' + source)
    print(json.dumps(rows))
