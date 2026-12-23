"""Send and receive HL7 messages over MLLP, the usual connection for HL7 v2.

MLLP puts one byte before a message and two after it, so that the other side
knows where it ends. There is no encryption and no login in MLLP. Hospitals
use it inside a protected network only.
"""
import socket
from threading import Event, Thread

START, END = b"\x0b", b"\x1c\x0d"
MAX_SIZE = 1_000_000  # bytes
WAIT_SECONDS = 5


def cut_message(data: bytes) -> tuple[bytes | None, bytes]:
    """Return the first complete message, or None, and the bytes that remain."""
    begin = data.find(START)
    end = data.find(END, begin)
    if begin == -1 or end == -1:
        return None, data
    return data[begin + 1:end], data[end + len(END):]


def read_one(connection: socket.socket, data: bytes = b"") -> tuple[bytes | None, bytes]:
    """Read until a message is complete. It can arrive in many small pieces."""
    while True:
        message, data = cut_message(data)
        if message is not None:
            return message, data
        if len(data) > MAX_SIZE:
            raise ValueError("The message is too large.")
        piece = connection.recv(4096)
        if not piece:  # the other side closed the connection
            return None, data
        data += piece


def send(text: str, address: tuple[str, int]) -> str:
    """Send a message and return the reply. Raises OSError or ValueError."""
    with socket.create_connection(address, timeout=WAIT_SECONDS) as connection:
        connection.sendall(START + text.encode("utf-8") + END)
        reply, _ = read_one(connection)
    if reply is None:
        raise ValueError("The connection was closed without a reply.")
    return reply.decode("utf-8")


class Receiver(Thread):
    """Waits for messages in its own thread, one sender at a time.

    It listens on 127.0.0.1, so only programs on this computer can reach it.
    """

    def __init__(self, port: int, answer):
        """answer is a function: bytes of a message -> text of the reply.

        Raises OSError when the port is already in use.
        """
        super().__init__(daemon=True)  # it never keeps the program open
        self.answer = answer
        self.stopping = Event()
        self.sender = None  # the connection that is open now
        self.socket = socket.create_server(("127.0.0.1", port))
        self.socket.settimeout(0.2)  # look at self.stopping five times a second
        self.port = self.socket.getsockname()[1]

    def run(self) -> None:  # start() calls this in the new thread
        with self.socket:
            while not self.stopping.is_set():
                try:
                    connection, _ = self.socket.accept()
                except TimeoutError:
                    continue
                with connection:
                    self.sender = connection
                    self.talk(connection)
                    self.sender = None

    def talk(self, connection: socket.socket) -> None:
        """Answer every message of one sender, until it stops or is silent."""
        connection.settimeout(WAIT_SECONDS)
        data = b""
        try:
            while not self.stopping.is_set():
                message, data = read_one(connection, data)
                if message is None:
                    return
                connection.sendall(START + self.answer(message).encode("utf-8") + END)
        except (OSError, ValueError):
            return  # this sender is gone or sends nonsense: wait for the next one

    def stop(self) -> None:
        """Stop, also when a sender is connected but silent."""
        self.stopping.set()
        sender = self.sender
        if sender is not None:
            try:
                sender.shutdown(socket.SHUT_RD)  # recv() returns; a reply can still go out
            except OSError:
                pass  # it was already closed
        self.join()
