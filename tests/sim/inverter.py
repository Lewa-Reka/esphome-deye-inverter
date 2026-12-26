# Copyright 2025 Lewa-Reka <lewareka.yt@gmail.com>
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os
import select
import struct
import threading
import tty

READ, WRITE_ONE, WRITE_MANY = 0x03, 0x06, 0x10
ILLEGAL_ADDRESS = 0x02


def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return struct.pack("<H", crc)


class Inverter:
    def __init__(self, port, registers=None, address=1, fill=lambda address: 0):
        self.port = port
        self.address = address
        self.registers = dict(registers or {})
        self.fill = fill
        self.rejected = set()
        self.silent = False
        self.broken_crc = False
        self.reads = []
        self.on_read = {}
        self.writes = []
        self._stop = threading.Event()

    def __enter__(self):
        self._master, self._slave = os.openpty()
        tty.setraw(self._slave)
        if os.path.lexists(self.port):
            os.unlink(self.port)
        os.symlink(os.ttyname(self._slave), self.port)
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_):
        self._stop.set()
        self._thread.join()
        os.unlink(self.port)
        os.close(self._master)
        os.close(self._slave)

    def _serve(self):
        buffer = b""
        while not self._stop.is_set():
            if not select.select([self._master], [], [], 0.05)[0]:
                buffer = b""
                continue
            buffer += os.read(self._master, 512)
            while request := self._take(buffer):
                buffer = buffer[len(request):]
                if request[0] != self.address:
                    continue
                reply = self._answer(request[:-2])
                if self.silent:
                    continue
                crc = crc16(reply)
                os.write(self._master, reply + (bytes(b ^ 0xFF for b in crc) if self.broken_crc else crc))

    @staticmethod
    def _take(buffer):
        if len(buffer) < 8:
            return None
        size = 9 + buffer[6] if buffer[1] == WRITE_MANY else 8
        frame = buffer[:size]
        return frame if len(frame) == size and crc16(frame[:-2]) == frame[-2:] else None

    def _answer(self, request):
        function, start, value = struct.unpack(">BHH", request[1:6])
        addresses = [start] if function == WRITE_ONE else range(start, start + value)
        words = [value] if function == WRITE_ONE else struct.unpack(f">{len(request[7:]) // 2}H", request[7:])
        if function in (WRITE_ONE, WRITE_MANY):
            self.writes.extend(zip(addresses, words))
        if function not in (READ, WRITE_ONE, WRITE_MANY) or self.rejected.intersection(addresses):
            return bytes([self.address, function | 0x80, ILLEGAL_ADDRESS])
        if function == READ:
            self.reads.append((start, value))
            words = [self.registers.get(a, self.fill(a)) for a in addresses]
            reply = bytes([self.address, READ, 2 * value]) + struct.pack(f">{value}H", *words)
            for register in self.on_read.keys() & set(addresses):
                self.on_read.pop(register)()
            return reply
        if not self.silent:
            self.registers.update(zip(addresses, words))
        return request[:6]
