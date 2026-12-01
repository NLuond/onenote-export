"""
onestore.py - Parser fuer OneNote-Abschnittsdateien (.one), Format MS-ONESTORE.

Nur Python-Standardbibliothek. Liest:
  * Dateikopf, Transaktionslog (nur bestaetigte FileNodes werden gelesen)
  * Object Spaces (Abschnitt + jede Seite), Revisionen, Global-ID-Tabellen
  * Objekte inkl. PropertySets
  * FileDataStore (eingebettete Bilder / Dateien in Originalqualitaet)
"""
import struct
import uuid

NIL_GUID = uuid.UUID(int=0)

# ---------------------------------------------------------------- Basistypen


class ExtGUID(tuple):
    """(guid, n) - ExtendedGUID"""
    __slots__ = ()

    def __new__(cls, guid, n):
        return tuple.__new__(cls, (guid, n))

    @property
    def guid(self):
        return self[0]

    @property
    def n(self):
        return self[1]

    def is_nil(self):
        return self[0] == NIL_GUID and self[1] == 0

    def __repr__(self):
        return "{%s},%d" % (self[0], self[1])


NIL_EXT = ExtGUID(NIL_GUID, 0)


def read_guid(b, o):
    return uuid.UUID(bytes_le=bytes(b[o:o + 16]))


def read_extguid(b, o):
    return ExtGUID(read_guid(b, o), struct.unpack_from("<I", b, o + 16)[0])


class Ref:
    __slots__ = ("stp", "cb")

    def __init__(self, stp, cb):
        self.stp, self.cb = stp, cb

    def is_nil(self):
        return self.stp in (0xFFFFFFFFFFFFFFFF, 0xFFFFFFFF) or (self.stp == 0 and self.cb == 0)

    def __repr__(self):
        return "Ref(%#x,%d)" % (self.stp, self.cb)


def read_ref64x32(b, o):
    stp, cb = struct.unpack_from("<QI", b, o)
    if stp == 0xFFFFFFFFFFFFFFFF:
        return Ref(stp, 0)
    return Ref(stp, cb)


# ---------------------------------------------------------------- JCIDs / Properties

JCID = {
    0x00060007: "SectionNode", 0x00060008: "PageSeriesNode", 0x0006000B: "PageNode",
    0x0006000C: "OutlineNode", 0x0006000D: "OutlineElementNode", 0x0006000E: "RichTextOENode",
    0x00060011: "ImageNode", 0x00060012: "NumberListNode", 0x00060019: "OutlineGroup",
    0x00060022: "TableNode", 0x00060023: "TableRowNode", 0x00060024: "TableCellNode",
    0x0006002C: "TitleNode", 0x00020030: "PageMetaData", 0x00020031: "SectionMetaData",
    0x00060035: "EmbeddedFileNode", 0x00060037: "PageManifestNode", 0x00020038: "ConflictPageMetaData",
    0x0006003C: "VersionHistoryContent", 0x0006003D: "VersionProxy",
    0x00120043: "NoteTagSharedDefinitionContainer", 0x00020044: "RevisionMetaData",
    0x00020046: "VersionHistoryMetaData", 0x0012004D: "ParagraphStyleObject",
    0x00080036: "EmbeddedFileContainer", 0x00080039: "PictureContainer14",
    0x00120001: "ReadOnlyPersistablePropertyContainerForAuthor",
    0x00020001: "PersistablePropertyContainerForTOC",
}

PROP = {
    0x08001C00: "LayoutTightLayout", 0x14001C01: "PageWidth", 0x14001C02: "PageHeight",
    0x0C001C03: "OutlineElementChildLevel", 0x08001C04: "Bold", 0x08001C05: "Italic",
    0x08001C06: "Underline", 0x08001C07: "Strikethrough", 0x08001C08: "Superscript",
    0x08001C09: "Subscript", 0x1C001C0A: "Font", 0x10001C0B: "FontSize", 0x14001C0C: "FontColor",
    0x14001C0D: "Highlight", 0x1C001C12: "RgOutlineIndentDistance", 0x0C001C13: "BodyTextAlignment",
    0x14001C14: "OffsetFromParentHoriz", 0x14001C15: "OffsetFromParentVert",
    0x1C001C1A: "NumberListFormat", 0x14001C1B: "LayoutMaxWidth", 0x14001C1C: "LayoutMaxHeight",
    0x24001C1F: "ContentChildNodes", 0x24001C20: "ElementChildNodes", 0x08001E1E: "EnableHistory",
    0x1C001C22: "RichEditTextUnicode", 0x24001C26: "ListNodes",
    0x1C001C30: "NotebookManagementEntityGuid", 0x08001C34: "OutlineElementRTL",
    0x14001C3B: "LanguageID", 0x14001C3E: "LayoutAlignmentInParent", 0x20001C3F: "PictureContainer",
    0x14001C4C: "PageMarginTop", 0x14001C4D: "PageMarginBottom", 0x14001C4E: "PageMarginLeft",
    0x14001C4F: "PageMarginRight", 0x1C001C52: "ListFont", 0x18001C65: "TopologyCreationTimeStamp",
    0x14001C84: "LayoutAlignmentSelf", 0x08001C87: "IsTitleTime", 0x08001C88: "IsBoilerText",
    0x14001C8B: "PageSize", 0x08001C8E: "PortraitPage", 0x08001C91: "EnforceOutlineStructure",
    0x08001C92: "EditRootRTL", 0x08001CB2: "CannotBeSelected", 0x08001CB4: "IsTitleText",
    0x08001CB5: "IsTitleDate", 0x14001CB7: "ListRestart", 0x08001CBD: "IsLayoutSizeSetByUser",
    0x14001CCB: "ListSpacingMu", 0x14001CDB: "LayoutOutlineReservedWidth",
    0x08001CDC: "LayoutResolveChildCollisions", 0x08001CDE: "IsReadOnly",
    0x14001CEC: "LayoutMinimumOutlineWidth", 0x14001CF1: "LayoutCollisionPriority",
    0x1C001CF3: "CachedTitleString", 0x08001CF9: "DescendantsCannotBeMoved",
    0x10001CFE: "RichEditTextLangID", 0x08001CFF: "LayoutTightAlignment", 0x0C001D01: "Charset",
    0x14001D09: "CreationTimeStamp", 0x08001D0C: "Deletable", 0x10001D0E: "ListMSAAIndex",
    0x08001D13: "IsBackground", 0x14001D24: "IRecordMedia", 0x1C001D3C: "CachedTitleStringFromPage",
    0x14001D57: "RowCount", 0x14001D58: "ColumnCount", 0x08001D5E: "TableBordersVisible",
    0x24001D5F: "StructureElementChildNodes", 0x2C001D63: "ChildGraphSpaceElementNodes",
    0x1C001D66: "TableColumnWidths", 0x1C001D75: "Author", 0x18001D77: "LastModifiedTimeStamp",
    0x20001D78: "AuthorOriginal", 0x20001D79: "AuthorMostRecent", 0x14001D7A: "LastModifiedTime",
    0x08001D7C: "IsConflictPage", 0x1C001D7D: "TableColumnsLocked",
    0x14001D82: "SchemaRevisionInOrderToRead", 0x08001D96: "IsConflictObjectForRender",
    0x20001D9B: "EmbeddedFileContainer", 0x1C001D9C: "EmbeddedFileName",
    0x1C001D9D: "SourceFilepath", 0x1C001D9E: "ConflictingUserName", 0x1C001DD7: "ImageFilename",
    0x08001DDB: "IsConflictObjectForSelection", 0x14001DFF: "PageLevel",
    0x1C001E12: "TextRunIndex", 0x24001E13: "TextRunFormatting", 0x08001E14: "Hyperlink",
    0x0C001E15: "UnderlineType", 0x08001E16: "Hidden", 0x08001E19: "HyperlinkProtected",
    0x08001E22: "TextRunIsEmbeddedObject", 0x14001E26: "CellShadingColor",
    0x1C001E58: "ImageAltText", 0x08003401: "MathFormatting", 0x2000342C: "ParagraphStyle",
    0x1400342E: "ParagraphSpaceBefore", 0x1400342F: "ParagraphSpaceAfter",
    0x14003430: "ParagraphLineSpacingExact", 0x24003442: "MetaDataObjectsAboveGraphSpace",
    0x24003458: "TextRunDataObject", 0x40003499: "TextRunData", 0x1C00345A: "ParagraphStyleId",
    0x08003462: "HasVersionPages", 0x10003463: "ActionItemType", 0x10003464: "NoteTagShape",
    0x14003465: "NoteTagHighlightColor", 0x14003466: "NoteTagTextColor",
    0x14003467: "NoteTagPropertyStatus", 0x1C003468: "NoteTagLabel", 0x1400346E: "NoteTagCreated",
    0x1400346F: "NoteTagCompleted", 0x20003488: "NoteTagDefinitionOid", 0x04003489: "NoteTagStates",
    0x10003470: "ActionItemStatus", 0x0C003473: "ActionItemSchemaVersion",
    0x08003476: "ReadingOrderRTL", 0x0C003477: "ParagraphAlignment",
    0x3400347B: "VersionHistoryGraphSpaceContextNodes", 0x14003480: "DisplayedPageNumber",
    0x1C00349B: "SectionDisplayName", 0x1C00348A: "NextStyle", 0x200034C8: "WebPictureContainer14",
    0x140034CB: "ImageUploadState", 0x1C003498: "TextExtendedAscii", 0x140034CD: "PictureWidth",
    0x140034CE: "PictureHeight", 0x14001D0F: "PageMarginOriginX", 0x14001D10: "PageMarginOriginY",
    0x1C001E20: "WzHyperlinkUrl", 0x1400346B: "TaskTagDueDate", 0x1C001DE9: "IsDeletedGraphSpaceContent",
}

FILE_DATA_HEADER = uuid.UUID("{BDE316E7-2665-4511-A4C4-8D4D0B7A9EAC}")
FILE_NODE_LIST_MAGIC = 0xA4567AB1F5F7F4C4


class OneStoreError(Exception):
    pass


# ---------------------------------------------------------------- PropertySet


class PropertySet:
    """Ein dekodiertes PropertySet. props: {name_or_hex: value}"""
    __slots__ = ("props", "raw")

    def __init__(self):
        self.props = {}
        self.raw = {}   # prop id -> value (inkl. unbekannter)

    def get(self, name, default=None):
        return self.props.get(name, default)

    def __repr__(self):
        return "PropertySet(%r)" % self.props


class _Streams:
    def __init__(self, oids, osids, ctxids):
        self.oids, self.osids, self.ctxids = oids, osids, ctxids
        self.io = self.iosid = self.ictx = 0

    def oid(self):
        v = self.oids[self.io] if self.io < len(self.oids) else None
        self.io += 1
        return v

    def osid(self):
        v = self.osids[self.iosid] if self.iosid < len(self.osids) else None
        self.iosid += 1
        return v

    def ctx(self):
        v = self.ctxids[self.ictx] if self.ictx < len(self.ctxids) else None
        self.ictx += 1
        return v


def _cnt(b, o, size=4):
    c, = struct.unpack_from("<I", b, o)
    if c * size > len(b) - o:
        raise OneStoreError("unplausible Anzahl %d" % c)
    return c


def _parse_propset(b, o, st, depth=0):
    if depth > 64:
        raise OneStoreError("PropertySet zu tief verschachtelt")
    n, = struct.unpack_from("<H", b, o)
    o += 2
    if 4 * n > len(b) - o:
        raise OneStoreError("unplausible Property-Anzahl")
    prids = struct.unpack_from("<%dI" % n, b, o)
    o += 4 * n
    ps = PropertySet()
    for prid in prids:
        typ = (prid >> 26) & 0x1F
        val = None
        if typ == 0x1:
            val = None
        elif typ == 0x2:
            val = bool(prid >> 31)
        elif typ == 0x3:
            val = b[o]
            o += 1
        elif typ == 0x4:
            val, = struct.unpack_from("<H", b, o)
            o += 2
        elif typ == 0x5:
            val = bytes(b[o:o + 4])
            o += 4
        elif typ == 0x6:
            val = bytes(b[o:o + 8])
            o += 8
        elif typ == 0x7:
            cb = _cnt(b, o, 1)
            o += 4
            val = bytes(b[o:o + cb])
            o += cb
        elif typ == 0x8:
            val = st.oid()
        elif typ == 0x9:
            c = _cnt(b, o, 0)
            o += 4
            if c > 1000000:
                raise OneStoreError("unplausible Anzahl")
            val = [st.oid() for _ in range(c)]
        elif typ == 0xA:
            val = st.osid()
        elif typ == 0xB:
            c = _cnt(b, o, 0)
            o += 4
            if c > 1000000:
                raise OneStoreError("unplausible Anzahl")
            val = [st.osid() for _ in range(c)]
        elif typ == 0xC:
            val = st.ctx()
        elif typ == 0xD:
            c = _cnt(b, o, 0)
            o += 4
            if c > 1000000:
                raise OneStoreError("unplausible Anzahl")
            val = [st.ctx() for _ in range(c)]
        elif typ == 0x10:
            c = _cnt(b, o, 2)
            o += 4
            val = []
            if c:
                o += 4  # prid der Elemente
                for _ in range(c):
                    sub, o = _parse_propset(b, o, st, depth + 1)
                    val.append(sub)
        elif typ == 0x11:
            val, o = _parse_propset(b, o, st, depth + 1)
        else:
            raise OneStoreError("Unbekannter Property-Typ %#x" % typ)
        # boolValue-Bit fuer die Map ignorieren (gehoert zum Wert, nicht zur ID)
        pid = prid & 0x7FFFFFFF
        ps.raw[pid] = val
        ps.props[PROP.get(pid, "0x%08X" % pid)] = val
    return ps, o


# ---------------------------------------------------------------- Objekt


class Obj:
    __slots__ = ("oid", "jcid", "props", "file_ref", "ext", "space")

    def __init__(self, oid, jcid):
        self.oid, self.jcid = oid, jcid
        self.props = None
        self.file_ref = None
        self.ext = None
        self.space = None

    @property
    def type(self):
        return JCID.get(self.jcid, "0x%08X" % self.jcid)

    def get(self, name, default=None):
        return self.props.get(name, default) if self.props else default

    def __repr__(self):
        return "<Obj %s %r>" % (self.type, self.oid)


# ---------------------------------------------------------------- Datei


class OneStore:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.b = memoryview(f.read())
        self.warnings = []
        self.encrypted = False
        self._read_header()
        self._read_transaction_log()
        self.file_data = {}        # guid -> (offset, length)
        self.spaces = {}           # gosid -> ObjectSpace
        self.space_order = []
        self.root_gosid = None
        self._read_root()

    # -- Header ------------------------------------------------------------
    def _read_header(self):
        b = self.b
        self.guid_file_type = read_guid(b, 0)
        self.guid_file_format = read_guid(b, 48)
        if str(self.guid_file_type).upper() == "7B5C52E4-D88C-4DA7-AEB1-5378D02996D3":
            self.kind = "one"
        elif str(self.guid_file_type).upper() == "43FF2FA1-EFD9-4C76-9EE2-10EA5722765F":
            self.kind = "onetoc2"
        else:
            raise OneStoreError("Keine OneNote-Datei (unbekannte Datei-Typ-GUID %s). "
                                "Hinweis: Dateien direkt aus OneDrive/SharePoint (FSSHTTP) muessen "
                                "erst in OneNote Desktop via 'Exportieren > Abschnitt (.one)' gespeichert werden."
                                % self.guid_file_type)
        self.c_transactions, = struct.unpack_from("<I", b, 96)
        self.fcr_transaction_log = read_ref64x32(b, 160)
        self.fcr_root = read_ref64x32(b, 172)

    def _read_transaction_log(self):
        self.list_limits = {}
        ref = self.fcr_transaction_log
        done = 0
        b = self.b
        guard = 0
        while not ref.is_nil() and done < self.c_transactions and guard < 100000:
            guard += 1
            n = (ref.cb - 12) // 8
            o = ref.stp
            for i in range(n):
                src, sw = struct.unpack_from("<II", b, o + i * 8)
                if src == 0:
                    continue
                if src == 1:
                    done += 1
                    if done >= self.c_transactions:
                        break
                else:
                    self.list_limits[src] = sw
            ref = read_ref64x32(b, o + n * 8)

    # -- FileNodeList ------------------------------------------------------
    def read_list(self, ref):
        """Liefert Liste von (fnid, data_offset, size, Ref|None) aller gueltigen FileNodes."""
        b = self.b
        nodes = []
        limit = None
        list_id = None
        seen = set()
        while not ref.is_nil():
            if ref.stp in seen or ref.stp + ref.cb > len(b):
                break
            seen.add(ref.stp)
            o = ref.stp
            end = ref.stp + ref.cb
            magic, list_id, seq = struct.unpack_from("<QII", b, o)
            if magic != FILE_NODE_LIST_MAGIC:
                self.warnings.append("FileNodeList-Magic falsch bei %#x" % o)
                break
            if limit is None:
                limit = self.list_limits.get(list_id)
            o += 16
            stop = False
            while o + 4 <= end - 20:
                if limit is not None and len(nodes) >= limit:
                    stop = True
                    break
                hdr, = struct.unpack_from("<I", b, o)
                fnid = hdr & 0x3FF
                size = (hdr >> 10) & 0x1FFF
                if fnid == 0 or size == 0:
                    break
                if fnid == 0xFF:  # ChunkTerminatorFND
                    break
                stp_fmt = (hdr >> 23) & 3
                cb_fmt = (hdr >> 25) & 3
                base = (hdr >> 27) & 0xF
                p = o + 4
                r = None
                if base in (1, 2):
                    if stp_fmt == 0:
                        stp, = struct.unpack_from("<Q", b, p); p += 8
                    elif stp_fmt == 1:
                        stp, = struct.unpack_from("<I", b, p); p += 4
                    elif stp_fmt == 2:
                        stp = struct.unpack_from("<H", b, p)[0] * 8; p += 2
                    else:
                        stp = struct.unpack_from("<I", b, p)[0] * 8; p += 4
                    if cb_fmt == 0:
                        cb, = struct.unpack_from("<I", b, p); p += 4
                    elif cb_fmt == 1:
                        cb, = struct.unpack_from("<Q", b, p); p += 8
                    elif cb_fmt == 2:
                        cb = b[p] * 8; p += 1
                    else:
                        cb = struct.unpack_from("<H", b, p)[0] * 8; p += 2
                    r = Ref(stp, cb)
                nodes.append((fnid, p, o + size - p, r, base))
                o += size
            if stop:
                break
            ref = read_ref64x32(b, end - 20)
        return nodes

    # -- Root --------------------------------------------------------------
    def _read_root(self):
        b = self.b
        for fnid, p, sz, r, base in self.read_list(self.fcr_root):
            if fnid == 0x004:
                self.root_gosid = read_extguid(b, p)
            elif fnid == 0x008:
                gosid = read_extguid(b, p)
                self.space_order.append(gosid)
                self.spaces[gosid] = ObjectSpace(self, gosid, r)
            elif fnid == 0x090:
                self._read_file_data_store(r)

    def _read_file_data_store(self, ref):
        b = self.b
        for fnid, p, sz, r, base in self.read_list(ref):
            if fnid != 0x094:
                continue
            guid = read_guid(b, p)
            o = r.stp
            if read_guid(b, o) != FILE_DATA_HEADER:
                self.warnings.append("FileDataStoreObject ohne Header %s" % guid)
                continue
            ln, = struct.unpack_from("<Q", b, o + 16)
            self.file_data[guid] = (o + 36, ln)

    def file_bytes(self, guid):
        o, ln = self.file_data[guid]
        return bytes(self.b[o:o + ln])


# ---------------------------------------------------------------- Object Space


class Revision:
    def __init__(self, rid, dep):
        self.rid, self.dep = rid, dep
        self.objects = {}   # ExtGUID oid -> Obj
        self.roots = {}     # role -> ExtGUID


class ObjectSpace:
    def __init__(self, store, gosid, ref):
        self.store = store
        self.gosid = gosid
        self.revisions = {}
        self.role_map = {}
        self._objects = None
        self._roots = None
        self._load(ref)

    def _load(self, ref):
        s = self.store
        rev_list_ref = None
        for fnid, p, sz, r, base in s.read_list(ref):
            if fnid == 0x010:
                rev_list_ref = r  # letzte gewinnt
        if rev_list_ref is None:
            return
        b = s.b
        cur = None
        gid = {}
        for fnid, p, sz, r, base in s.read_list(rev_list_ref):
            if fnid in (0x01B, 0x01E, 0x01F):
                rid = read_extguid(b, p)
                dep = read_extguid(b, p + 20)
                if fnid == 0x01B:
                    role, = struct.unpack_from("<I", b, p + 48)
                    ctx = NIL_EXT
                else:
                    role, = struct.unpack_from("<I", b, p + 40)
                    ctx = read_extguid(b, p + 46) if fnid == 0x01F else NIL_EXT
                cur = Revision(rid, dep)
                self.revisions[rid] = cur
                self.role_map[(ctx, role)] = rid
                gid = {}
            elif fnid == 0x01C:
                cur = None
            elif cur is None:
                if fnid == 0x05C:
                    self.role_map[(NIL_EXT, struct.unpack_from("<I", b, p + 20)[0])] = read_extguid(b, p)
                elif fnid == 0x05D:
                    self.role_map[(read_extguid(b, p + 24), struct.unpack_from("<I", b, p + 20)[0])] = read_extguid(b, p)
                continue
            elif fnid == 0x0B0:
                self._read_object_group(r, cur)
            elif fnid == 0x07C:
                s.encrypted = True
            elif fnid in (0x021, 0x022):
                gid = {}
            elif fnid == 0x024:
                idx, = struct.unpack_from("<I", b, p)
                gid[idx] = read_guid(b, p + 4)
            elif fnid in (0x02D, 0x02E, 0x041, 0x042, 0x0A4, 0x0A5, 0x0C4, 0x0C5, 0x072, 0x073):
                self._declare(fnid, p, r, cur, gid)
            elif fnid == 0x05A:
                cur.roots[struct.unpack_from("<I", b, p + 20)[0]] = read_extguid(b, p)
            elif fnid == 0x059:
                cid, role = struct.unpack_from("<II", b, p)
                cur.roots[role] = self._cid(cid, gid)

    def _read_object_group(self, ref, rev):
        s = self.store
        b = s.b
        gid = {}
        for fnid, p, sz, r, base in s.read_list(ref):
            if fnid in (0x021, 0x022):
                gid = {}
            elif fnid == 0x024:
                idx, = struct.unpack_from("<I", b, p)
                gid[idx] = read_guid(b, p + 4)
            elif fnid in (0x02D, 0x02E, 0x041, 0x042, 0x0A4, 0x0A5, 0x0C4, 0x0C5, 0x072, 0x073):
                self._declare(fnid, p, r, rev, gid)

    @staticmethod
    def _cid(v, gid):
        n = v & 0xFF
        idx = v >> 8
        g = gid.get(idx)
        if g is None:
            return None
        return ExtGUID(g, n)

    def _declare(self, fnid, p, r, rev, gid):
        b = self.store.b
        if fnid in (0x072, 0x073):
            cid, jcid = struct.unpack_from("<II", b, p)
            q = p + 8 + (1 if fnid == 0x072 else 4)
            cch, = struct.unpack_from("<I", b, q)
            ref_s = bytes(b[q + 4:q + 4 + cch * 2]).decode("utf-16-le", "replace")
            q += 4 + cch * 2
            cch, = struct.unpack_from("<I", b, q)
            ext = bytes(b[q + 4:q + 4 + cch * 2]).decode("utf-16-le", "replace")
            oid = self._cid(cid, gid)
            if oid is None:
                return
            o = Obj(oid, jcid)
            o.file_ref, o.ext, o.space = ref_s, ext, self
            rev.objects[oid] = o
            return
        if fnid in (0x02D, 0x02E):
            cid, = struct.unpack_from("<I", b, p)
            w, = struct.unpack_from("<H", b, p + 4)
            jcid = 0x00020000 | (w & 0x3FF)
        elif fnid in (0x041, 0x042):
            cid, = struct.unpack_from("<I", b, p)
            jcid = None  # Revision eines bestehenden Objekts
        else:
            cid, jcid = struct.unpack_from("<II", b, p)
        oid = self._cid(cid, gid)
        if oid is None:
            return
        if jcid is None:
            old = self._lookup_any(oid)
            jcid = old.jcid if old else 0
        o = Obj(oid, jcid)
        o.space = self
        if jcid and not (jcid >> 17) & 1:      # kein PropertySet (z. B. Binaerdaten)
            o.props = PropertySet()
            rev.objects[oid] = o
            return
        try:
            o.props = self._read_propset_obj(r, gid)
        except Exception as e:  # defekte Objekte nicht fatal
            self.store.warnings.append("Objekt %r: %s" % (oid, e))
            o.props = PropertySet()
        rev.objects[oid] = o

    def _lookup_any(self, oid):
        for rv in self.revisions.values():
            if oid in rv.objects:
                return rv.objects[oid]
        return None

    def _read_propset_obj(self, r, gid):
        b = self.store.b
        o = r.stp

        def stream(o):
            h, = struct.unpack_from("<I", b, o)
            cnt = h & 0xFFFFFF
            ext = (h >> 30) & 1
            osid_np = (h >> 31) & 1
            ids = [self._cid(v, gid) for v in struct.unpack_from("<%dI" % cnt, b, o + 4)]
            return ids, ext, osid_np, o + 4 + 4 * cnt

        oids, ext, osid_np, o = stream(o)
        osids, ctxs = [], []
        if not osid_np:
            osids, ext, _, o = stream(o)
            if ext:
                ctxs, _, _, o = stream(o)
        ps, _ = _parse_propset(b, o, _Streams(oids, osids, ctxs))
        return ps

    # -- aufgeloester Zustand ---------------------------------------------
    def current_rid(self):
        rid = self.role_map.get((NIL_EXT, 1))
        if rid is None and self.revisions:
            rid = list(self.revisions)[-1]
        return rid

    def _resolve(self):
        rid = self.current_rid()
        chain = []
        seen = set()
        while rid is not None and not rid.is_nil() and rid in self.revisions and rid not in seen:
            seen.add(rid)
            chain.append(self.revisions[rid])
            rid = self.revisions[rid].dep
        objs, roots = {}, {}
        for rv in reversed(chain):
            objs.update(rv.objects)
            roots.update(rv.roots)
        self._objects, self._roots = objs, roots

    @property
    def objects(self):
        if self._objects is None:
            self._resolve()
        return self._objects

    @property
    def roots(self):
        if self._roots is None:
            self._resolve()
        return self._roots

    def get(self, oid):
        return self.objects.get(oid) if oid is not None else None

    def root(self, role=1):
        return self.get(self.roots.get(role))
