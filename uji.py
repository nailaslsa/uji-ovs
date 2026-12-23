#!/usr/bin/env python3
"""Uji Open vSwitch dengan variasi host aktif. Jalankan: sudo python3 uji.py"""
import subprocess as sp, json, random, csv, time, re

ULANG = 30          # uji coba: 1, pengujian penuh: 30
HOST = (4, 8, 16, 32)
BEBAN = (10, 100, 500)   # Mbps per pasangan
DURASI = 30        # detik

def sh(c): sp.run(c, shell=True, check=True)
def ns(h, c): return sp.Popen(f'ip netns exec h{h} {c}', shell=True, stdout=sp.PIPE, text=True)

def bersih():
    sp.run("pkill -f 'iperf3 -s'", shell=True)
    sp.run('ovs-vsctl --if-exists del-br s1', shell=True)
    for i in range(1, max(HOST) + 1):
        sp.run(f'ip netns del h{i}; ip link del v{i}', shell=True, stderr=sp.DEVNULL)

def uji(n, mbps):
    bersih()
    time.sleep(1)
    sh('ovs-vsctl add-br s1 -- set-fail-mode s1 standalone')
    for i in range(1, n + 1):
        sh(f'ip netns add h{i}; ip link add v{i} type veth peer name eth0 netns h{i}; '
           f'ovs-vsctl add-port s1 v{i}; ip link set v{i} up; '
           f'ip -n h{i} addr add 10.0.0.{i}/24 dev eth0; ip -n h{i} link set eth0 up')
    p = n // 2
    pasangan = [(i, i + p) for i in range(1, p + 1)]
    for a, b in pasangan:
        ns(b, 'iperf3 -s -D').wait()
        ns(a, f'ping -c 1 10.0.0.{b}').communicate()
    time.sleep(1)
    cpu = sp.Popen(f'LC_ALL=C mpstat 1 {DURASI}', shell=True, stdout=sp.PIPE, text=True)
    pings = [ns(a, f'ping -q -i 0.2 -c {DURASI * 5} 10.0.0.{b}') for a, b in pasangan]
    klien = [ns(a, f'iperf3 -c 10.0.0.{b} -u -b {mbps}M -l 1400 -t {DURASI} -J')
             for a, b in pasangan]
    hasil = [json.loads(x.communicate()[0])['end']['sum'] for x in klien]
    rtt = [float(re.search(r'= [\d.]+/([\d.]+)', x.communicate()[0]).group(1)) for x in pings]
    idle = float(cpu.communicate()[0].split()[-1])
    kirim = sum(h['packets'] for h in hasil)
    hilang = sum(h['lost_packets'] for h in hasil)
    return [(kirim - hilang) * 1400 * 8 / DURASI / 1e6,
            sum(rtt) / p,
            sum(h['jitter_ms'] for h in hasil) / p,
            hilang / kirim * 100,
            100 - idle]

daftar = [(n, m) for n in HOST for m in BEBAN] * ULANG
random.shuffle(daftar)
try:
    with open('hasil.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['host', 'mbps', 'throughput', 'rtt', 'jitter', 'loss', 'cpu'])
        for no, (n, m) in enumerate(daftar, 1):
            w.writerow([n, m, *uji(n, m)])
            f.flush()
            print(f'{no}/{len(daftar)} selesai: {n} host, {m} Mbps', flush=True)
finally:
    bersih()
