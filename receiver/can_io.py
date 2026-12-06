"""Waveshare USB-CAN-A standard Classical CAN, variable-length protocol.
Linux serial: 2,000,000 baud, 8 data bits, two stop bits, no flow control.
Bench use only. Arrival times are host monotonic times, not bus timestamps.
Protocol follows Waveshare USB-CAN-A Linux demo (see HARDWARE.md).
"""
import os
import select
import termios
import time
import tty

class Parser:
    def __init__(self):
        self.buffer = bytearray()
        self.invalid = 0
        self.commands = 0

    def feed(self, data):
        self.buffer.extend(data)
        frames = []
        while self.buffer:
            if self.buffer[0] != 0xaa:
                del self.buffer[0]
                self.invalid += 1
                continue
            if len(self.buffer) < 2:
                break
            kind = self.buffer[1]
            if kind == 0x55:
                if len(self.buffer) < 20:
                    break
                packet = self.buffer[:20]
                if sum(packet[2:19]) & 255 != packet[19]:
                    self.invalid += 1
                self.commands += 1
                del self.buffer[:20]
                continue
            # Only standard data frames, DLC 0..8. No extended/RTR support.
            if not 0xc0 <= kind <= 0xc8:
                del self.buffer[0]
                self.invalid += 1
                continue
            size = (kind & 15) + 5
            if len(self.buffer) < size:
                break
            packet = self.buffer[:size]
            if packet[-1] != 0x55 or int.from_bytes(packet[2:4], 'little') > 0x7ff:
                del self.buffer[0]
                self.invalid += 1
                continue
            frames.append((int.from_bytes(packet[2:4], 'little'), bytes(packet[4:-1])))
            del self.buffer[:size]
        return frames

class Adapter:
    def __init__(self, device):
        self.fd = os.open(device, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            import fcntl
            fcntl.ioctl(self.fd, termios.TIOCEXCL)
            tty.setraw(self.fd)
            a = termios.tcgetattr(self.fd)
            a[2] = termios.B2000000 | termios.CS8 | termios.CSTOPB | termios.CREAD | termios.CLOCAL
            a[4] = a[5] = termios.B2000000
            termios.tcsetattr(self.fd, termios.TCSANOW, a)
            termios.tcflush(self.fd, termios.TCIOFLUSH)
            packet = bytearray.fromhex('aa551203010000000000000000000100000000')
            packet.append(sum(packet[2:]) & 255)
            self.write(packet)
        except BaseException:
            self.close()
            raise
        self.parser = Parser()

    def write(self, packet):
        view = memoryview(packet)
        deadline = time.monotonic() + 2
        while view:
            if time.monotonic() > deadline:
                raise TimeoutError('Serial write timed out')
            if select.select([], [self.fd], [], .1)[1]:
                try:
                    view = view[os.write(self.fd, view):]
                except BlockingIOError:
                    pass

    def receive(self, timeout=.05):
        if not select.select([self.fd], [], [], timeout)[0]:
            return []
        try:
            data = os.read(self.fd, 4096)
        except BlockingIOError:
            return []
        if not data:
            raise OSError('CAN adapter disconnected')
        return self.parser.feed(data)

    def send(self, can_id, data):
        if not 0 <= can_id <= 0x7ff or len(data) > 8:
            raise ValueError('Standard CAN ID and DLC 0..8 required')
        self.write(bytes([0xaa, 0xc0 | len(data)]) + can_id.to_bytes(2, 'little') + data + b'\x55')

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
