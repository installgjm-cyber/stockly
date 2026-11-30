from __future__ import annotations

import struct
from dataclasses import dataclass

END_OF_ATTRIBUTES = 0x03
GROUP_OPERATION = 0x01
GROUP_JOB = 0x02
GROUP_PRINTER = 0x04
TAG_INTEGER = 0x21
TAG_BOOLEAN = 0x22
TAG_ENUM = 0x23
TAG_TEXT = 0x41
TAG_NAME = 0x42
TAG_KEYWORD = 0x44
TAG_URI = 0x45
TAG_CHARSET = 0x47
TAG_LANGUAGE = 0x48
TAG_MIME = 0x49

STATUS_OK = 0x0000
STATUS_BAD_REQUEST = 0x0400
STATUS_NOT_AUTHORIZED = 0x0403
STATUS_NOT_FOUND = 0x0406
STATUS_DOCUMENT_FORMAT_NOT_SUPPORTED = 0x040A
STATUS_OPERATION_NOT_SUPPORTED = 0x0501

OP_PRINT_JOB = 0x0002
OP_VALIDATE_JOB = 0x0004
OP_CREATE_JOB = 0x0005
OP_SEND_DOCUMENT = 0x0006
OP_CANCEL_JOB = 0x0008
OP_GET_JOB_ATTRIBUTES = 0x0009
OP_GET_JOBS = 0x000A
OP_GET_PRINTER_ATTRIBUTES = 0x000B

DOCUMENT_FORMATS = (
    "application/pdf",
    "application/vnd.ms-xpsdocument",
    "application/oxps",
    "image/jpeg",
    "image/png",
)
PRINT_COLOR_MODES = ("auto", "color", "monochrome")
PRINT_SCALING_MODES = ("auto", "fit", "none")
ATTRS_CHARSET = ("attributes-charset", TAG_CHARSET, "utf-8")
ATTRS_LANGUAGE = ("attributes-natural-language", TAG_LANGUAGE, "en")


@dataclass
class IPPRequest:
    version: tuple[int, int]
    operation: int
    request_id: int
    attributes: list[tuple[int, str, int, bytes]]
    document: bytes

    def values(self, name: str) -> list[bytes]:
        return [value for _, attr_name, _, value in self.attributes if attr_name == name]

    def text(self, name: str, default: str = "") -> str:
        values = self.values(name)
        return values[-1].decode("utf-8", errors="replace") if values else default

    def integer(self, name: str, default: int = 0) -> int:
        values = self.values(name)
        if not values or len(values[-1]) != 4:
            return default
        return struct.unpack(">i", values[-1])[0]

    def boolean(self, name: str, default: bool = False) -> bool:
        values = self.values(name)
        if not values or len(values[-1]) != 1:
            return default
        return values[-1] != b"\x00"


def parse_request(body: bytes) -> IPPRequest:
    if len(body) < 9:
        raise ValueError("IPP request is incomplete.")
    major, minor, operation, request_id = struct.unpack(">BBHI", body[:8])
    attributes: list[tuple[int, str, int, bytes]] = []
    offset = 8
    group = 0
    previous_name = ""
    while offset < len(body):
        tag = body[offset]
        offset += 1
        if tag == END_OF_ATTRIBUTES:
            return IPPRequest((major, minor), operation, request_id, attributes, body[offset:])
        if tag <= 0x0F:
            group = tag
            previous_name = ""
            continue
        if offset + 2 > len(body):
            raise ValueError("IPP attribute name length is incomplete.")
        name_length = struct.unpack(">H", body[offset:offset + 2])[0]
        offset += 2
        if offset + name_length + 2 > len(body):
            raise ValueError("IPP attribute is truncated.")
        if name_length:
            previous_name = body[offset:offset + name_length].decode("utf-8", errors="strict")
        name = previous_name
        offset += name_length
        value_length = struct.unpack(">H", body[offset:offset + 2])[0]
        offset += 2
        if offset + value_length > len(body):
            raise ValueError("IPP attribute value is truncated.")
        value = body[offset:offset + value_length]
        offset += value_length
        attributes.append((group, name, tag, value))
    raise ValueError("IPP end-of-attributes marker is missing.")


class IPPResponse:
    def __init__(self, request: IPPRequest, status: int = STATUS_OK):
        self.request = request
        self.status = status
        self.parts = bytearray(struct.pack(
            ">BBHI", request.version[0], request.version[1], status, request.request_id
        ))
        self.group(GROUP_OPERATION)
        self.text(*ATTRS_CHARSET)
        self.text(*ATTRS_LANGUAGE)
        self._previous_name = ""

    def group(self, tag: int) -> None:
        self.parts.append(tag)
        self._previous_name = ""

    def attribute(self, name: str, tag: int, value: bytes) -> None:
        encoded_name = b"" if name == self._previous_name else name.encode("utf-8")
        self.parts.append(tag)
        self.parts.extend(struct.pack(">H", len(encoded_name)))
        self.parts.extend(encoded_name)
        self.parts.extend(struct.pack(">H", len(value)))
        self.parts.extend(value)
        self._previous_name = name

    def text(self, name: str, tag: int, value: str) -> None:
        self.attribute(name, tag, value.encode("utf-8"))

    def integer(self, name: str, value: int, tag: int = TAG_INTEGER) -> None:
        self.attribute(name, tag, struct.pack(">i", value))

    def boolean(self, name: str, value: bool) -> None:
        self.attribute(name, TAG_BOOLEAN, b"\x01" if value else b"\x00")

    def finish(self) -> bytes:
        self.parts.append(END_OF_ATTRIBUTES)
        return bytes(self.parts)


def printer_attributes(
    request: IPPRequest,
    printer_uri: str,
    queue_length: int,
    printer_state: int,
    message: str,
) -> bytes:
    response = IPPResponse(request)
    response.group(GROUP_PRINTER)
    response.text("printer-uri-supported", TAG_URI, printer_uri)
    response.text("printer-uuid", TAG_URI, "urn:uuid:02bc2b42-7b35-48ed-99f5-85d776d6a321")
    response.text("uri-authentication-supported", TAG_KEYWORD, "none")
    response.text("uri-security-supported", TAG_KEYWORD, "none")
    response.text("document-format-default", TAG_MIME, "application/pdf")
    for document_format in DOCUMENT_FORMATS:
        response.text("document-format-supported", TAG_MIME, document_format)
    response.attribute("charset-supported", TAG_CHARSET, b"utf-8")
    response.attribute("natural-language-supported", TAG_LANGUAGE, b"en")
    response.integer("printer-state", printer_state, TAG_ENUM)
    response.attribute("printer-state-reasons", TAG_KEYWORD, b"none")
    response.boolean("printer-is-accepting-jobs", True)
    response.integer("queued-job-count", queue_length)
    response.text("printer-state-message", TAG_TEXT, message)
    response.text("printer-make-and-model", TAG_TEXT, "Epson L3210 via Maz-Print")
    response.text("printer-name", TAG_NAME, "Maz-Print - Epson L3210")
    response.text("printer-info", TAG_TEXT, "Maz-Print network printer for Epson L3210")
    response.text("printer-location", TAG_TEXT, "Maz-Print host")
    response.text("printer-device-id", TAG_TEXT, "MFG:Epson;MDL:L3210;CMD:PDF;")
    response.boolean("color-supported", True)
    response.text("print-color-mode-default", TAG_KEYWORD, "color")
    for color_mode in PRINT_COLOR_MODES:
        response.text("print-color-mode-supported", TAG_KEYWORD, color_mode)
    response.text("print-scaling-default", TAG_KEYWORD, "none")
    for scaling_mode in PRINT_SCALING_MODES:
        response.text("print-scaling-supported", TAG_KEYWORD, scaling_mode)
    response.boolean("multiple-document-jobs-supported", False)
    response.attribute("ipp-versions-supported", TAG_KEYWORD, b"1.1")
    response.attribute("ipp-versions-supported", TAG_KEYWORD, b"2.0")
    response.attribute("compression-supported", TAG_KEYWORD, b"none")
    response.attribute("media-supported", TAG_KEYWORD, b"iso_a4_210x297mm")
    response.attribute("media-supported", TAG_KEYWORD, b"na_letter_8.5x11in")
    for orientation in (3, 4):
        response.integer("orientation-requested-supported", orientation, TAG_ENUM)
    response.attribute("sides-supported", TAG_KEYWORD, b"one-sided")
    response.attribute("operations-supported", TAG_ENUM, struct.pack(">i", OP_PRINT_JOB))
    response.attribute("operations-supported", TAG_ENUM, struct.pack(">i", OP_GET_PRINTER_ATTRIBUTES))
    response.attribute("operations-supported", TAG_ENUM, struct.pack(">i", OP_VALIDATE_JOB))
    response.attribute("operations-supported", TAG_ENUM, struct.pack(">i", OP_CREATE_JOB))
    response.attribute("operations-supported", TAG_ENUM, struct.pack(">i", OP_SEND_DOCUMENT))
    response.attribute("operations-supported", TAG_ENUM, struct.pack(">i", OP_GET_JOB_ATTRIBUTES))
    response.attribute("operations-supported", TAG_ENUM, struct.pack(">i", OP_GET_JOBS))
    response.attribute("operations-supported", TAG_ENUM, struct.pack(">i", OP_CANCEL_JOB))
    return response.finish()


def job_attributes(request: IPPRequest, job_id: int, status: int, name: str, message: str = "") -> bytes:
    response = IPPResponse(request)
    response.group(GROUP_JOB)
    response.integer("job-id", job_id)
    response.text("job-name", TAG_NAME, name)
    response.integer("job-state", status, TAG_ENUM)
    response.attribute("job-state-reasons", TAG_KEYWORD, b"none")
    if message:
        response.text("job-state-message", TAG_TEXT, message)
    response.integer("job-k-octets", 0)
    return response.finish()


def error_response(request: IPPRequest, status: int, message: str = "") -> bytes:
    response = IPPResponse(request, status)
    if message:
        response.group(GROUP_OPERATION)
        response.text("status-message", TAG_TEXT, message)
    return response.finish()
