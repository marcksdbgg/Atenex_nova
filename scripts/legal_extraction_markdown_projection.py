"""Conservative CommonMark content projection with source character provenance.

Unsupported or ambiguous source mappings preserve the entire native string and
mark the primary projection unresolved. This module never repairs extracted text.
"""

import hashlib
import re
from importlib.metadata import version

from legal_extraction_metrics import normalize_with_spans
from markdown_it import MarkdownIt
from markdown_it.parser_inline import ParserInline
from markdown_it.rules_inline.state_inline import StateInline

PARSER_VERSION = '4.2.0'


class ProjectionUnresolved(ValueError):
    """Native syntax cannot be projected without guessing a source occurrence."""


class _TrackedState(StateInline):
    @property
    def pending(self):
        return getattr(self, '_pending_text', '')

    @pending.setter
    def pending(self, value):
        previous = getattr(self, '_pending_text', '')
        maps = getattr(self, '_pending_maps', [])
        if not value:
            maps = []
        elif value.startswith(previous):
            extra = value[len(previous):]
            if self.src[self.pos:self.pos + len(extra)] != extra:
                raise ProjectionUnresolved('Nonliteral pending text transformation')
            maps = maps + [[self.pos + i] for i in range(len(extra))]
        elif previous.startswith(value):
            maps = maps[:len(value)]
        else:
            raise ProjectionUnresolved('Unsupported pending text rewrite')
        self._pending_text, self._pending_maps = value, maps

    def pushPending(self):
        maps = self._pending_maps[:]
        token = super().pushPending()
        token.meta['character_origins'] = maps
        return token


def _token_maps(state, start, end, tokens):
    """Attach coordinates before native emphasis postprocessing removes markup."""
    raw = state.src[start:end]
    text_tokens = [t for t in tokens if t.type == 'text' and 'character_origins' not in t.meta]
    if text_tokens and ''.join(t.content for t in text_tokens) == raw:
        cursor = start
        for token in text_tokens:
            token.meta['character_origins'] = [[i] for i in range(cursor, cursor + len(token.content))]
            cursor += len(token.content)
    for token in tokens:
        token.meta.setdefault('source_interval', [start, end])
        if token.type == 'text' and 'character_origins' not in token.meta:
            if not token.content:
                token.meta['character_origins'] = []
                continue
            offset = raw.find(token.content)
            if offset < 0 or raw.find(token.content, offset + 1) >= 0:
                raise ProjectionUnresolved('Ambiguous native text occurrence')
            token.meta['character_origins'] = [[start + offset + i] for i in range(len(token.content))]
        elif token.type == 'text_special' and 'character_origins' not in token.meta:
            if token.markup != raw:
                raise ProjectionUnresolved('Native escape/entity source differs')
            token.meta['character_origins'] = ([list(range(start, end)) for _ in token.content]
                if token.content != raw else [[i] for i in range(start, end)])
        elif token.type == 'code_inline' and 'character_origins' not in token.meta:
            size = len(token.markup)
            if not size or not raw.startswith(token.markup) or not raw.endswith(token.markup):
                raise ProjectionUnresolved('Code span delimiters differ')
            values = [((' ' if char == '\n' else char), [start + size + i])
                      for i, char in enumerate(raw[size:-size])]
            text = ''.join(char for char, _ in values)
            if text.startswith(' ') and text.endswith(' ') and text.strip():
                values = values[1:-1]
            if ''.join(char for char, _ in values) != token.content:
                raise ProjectionUnresolved('Native inline code transformation differs')
            token.meta['character_origins'] = [origins for _, origins in values]


class _TrackedInline(ParserInline):
    def __init__(self):
        super().__init__()
        self.ruler.disable(['linkify', 'strikethrough'])
        # These two joining optimizations discard character-level provenance.
        # Keeping adjacent text nodes separate preserves their visible content.
        self.ruler2.disable(['strikethrough', 'fragments_join'])

    def tokenize(self, state):
        rules = self.ruler.getRules('')
        while state.pos < state.posMax:
            matched = False
            if state.level < state.md.options['maxNesting']:
                for rule in rules:
                    start, count = state.pos, len(state.tokens)
                    if rule(state, False):
                        _token_maps(state, start, state.pos, state.tokens[count:])
                        matched = True
                        break
            if not matched:
                state.pending += state.src[state.pos]
                state.pos += 1
        if state.pending:
            state.pushPending()

    def parse(self, src, md, env, tokens):
        state = _TrackedState(src, md, env, tokens)
        self.tokenize(state)
        for rule in self.ruler2.getRules(''):
            rule(state)
        return state.tokens


def _parser():
    if version('markdown-it-py') != PARSER_VERSION:
        raise ProjectionUnresolved('Unpinned CommonMark parser version')
    parser = MarkdownIt('commonmark', {'html': True, 'linkify': False, 'typographer': False})
    parser.inline = _TrackedInline()
    parser.core.ruler.disable(['inline', 'text_join'])
    parser.enable('table')
    return parser


def _only_comments(content):
    """Recognize complete comments separated solely by whitespace."""
    remaining = content.strip()
    while remaining:
        if not remaining.startswith('<!--'):
            return False
        end = remaining.find('-->', 4)
        if end < 0:
            return False
        remaining = remaining[end + 3:].strip()
    return True


def _inline_content(parser, content, env=None):
    tokens = parser.inline.parse(content, parser, {} if env is None else env, [])
    output, origins, metadata = [], [], []
    wrappers = {'em_open', 'em_close', 'strong_open', 'strong_close', 'link_open', 'link_close'}
    for token in tokens:
        interval = token.meta.get('source_interval', [0, 0])
        if token.type in {'text', 'text_special', 'code_inline'}:
            maps = [] if not token.content else token.meta.get('character_origins')
            if maps is None or len(maps) != len(token.content):
                raise ProjectionUnresolved('Missing inline character provenance')
            output.append(token.content)
            origins.extend(maps)
        elif token.type in {'softbreak', 'hardbreak'}:
            output.append('\n')
            origins.append(list(range(*interval)))
        elif token.type == 'image':
            metadata.append({'kind': 'image_omitted', 'source_interval': interval,
                             'alt': token.content, 'destination': token.attrGet('src')})
        elif token.type == 'html_inline':
            if _only_comments(token.content):
                metadata.append({'kind': 'comment_omitted', 'source_interval': interval})
            else:
                if content[slice(*interval)] != token.content:
                    raise ProjectionUnresolved('HTML token source differs')
                output.append(token.content)
                origins.extend([[i] for i in range(*interval)])
                metadata.append({'kind': 'unhandled_markup', 'source_interval': interval})
        elif token.type not in wrappers:
            raise ProjectionUnresolved('Unsupported inline token: ' + token.type)
    return ''.join(output), origins, metadata


def _source(raw):
    text, maps, index = [], [], 0
    while index < len(raw):
        char, positions = raw[index], [index]
        if char == '\r':
            char = '\n'
            if index + 1 < len(raw) and raw[index + 1] == '\n':
                positions.append(index + 1)
                index += 1
        text.append('\ufffd' if char == '\x00' else char)
        maps.append(positions)
        index += 1
    return ''.join(text), maps


def _spans(indices):
    spans = []
    for index in sorted(set(indices)):
        if spans and spans[-1][1] == index:
            spans[-1][1] += 1
        else:
            spans.append([index, index + 1])
    return spans


def _line_maps(content, line_range, source, lines, starts, *, fence=False):
    if line_range is None:
        raise ProjectionUnresolved('Missing block source lines')
    parts, maps = content.split('\n'), []
    first = line_range[0] + int(fence)
    for index, part in enumerate(parts):
        if index == len(parts) - 1 and not part:
            break
        line = first + index
        if line >= line_range[1] or line >= len(lines):
            raise ProjectionUnresolved('Content exceeds declared block lines')
        if part:
            offset = lines[line].find(part)
            if offset < 0 or lines[line].find(part, offset + 1) >= 0:
                raise ProjectionUnresolved('Ambiguous block text occurrence')
            maps.extend([[starts[line] + offset + i] for i in range(len(part))])
        if index < len(parts) - 1:
            position = starts[line] + len(lines[line])
            maps.append([position] if position < len(source) and source[position] == '\n' else [])
    if len(maps) != len(content):
        raise ProjectionUnresolved('Block character map length differs')
    return maps


_PREFIX = re.compile(r'[ \t]*(?:(?:>|[-+*]|[0-9]{1,9}[.)])[ \t]*)*')


def _row_cells(raw_line, source_start):
    """Mirror the pinned parser's escapedSplit, retaining exact pipe origins."""
    left = len(raw_line) - len(raw_line.lstrip())
    value = raw_line.strip()
    cells, chars, maps, escaped = [], [], [], False
    for index, char in enumerate(value):
        position = source_start + left + index
        if char == '|' and not escaped:
            cells.append((''.join(chars), maps))
            chars, maps = [], []
        elif char == '|' and escaped:
            if not chars or chars[-1] != '\\':
                raise ProjectionUnresolved('Escaped table pipe source differs')
            chars.pop()
            prior = maps.pop()
            chars.append('|')
            maps.append(prior + [position])
        else:
            chars.append(char)
            maps.append([position])
        escaped = char == '\\'
    cells.append((''.join(chars), maps))
    if cells and cells[0][0] == '':
        cells.pop(0)
    if cells and cells[-1][0] == '':
        cells.pop()
    result = []
    for text, origins in cells:
        start = len(text) - len(text.lstrip())
        end = len(text.rstrip())
        result.append((text.strip(), origins[start:end]))
    return result


def _table_maps(tokens, lines, starts):
    rows = {}
    for token in tokens:
        if token.type == 'inline':
            if token.map is None or token.map[1] != token.map[0] + 1:
                raise ProjectionUnresolved('Multiline table cell source unsupported')
            rows.setdefault(token.map[0], []).append(token)
    mapped = {}
    for line, inlines in rows.items():
        expected = [t.content for t in inlines]
        candidates = {}
        for offset in range(len(lines[line]) + 1):
            if not _PREFIX.fullmatch(lines[line][:offset]):
                continue
            cells = _row_cells(lines[line][offset:], starts[line] + offset)
            if len(cells) > len(expected) and any(text for text, _ in cells[len(expected):]):
                continue
            cells = cells[:len(expected)] + [('', [])] * max(0, len(expected) - len(cells))
            if [text for text, _ in cells] == expected:
                identity = tuple(tuple(tuple(v) for v in maps) for _, maps in cells)
                candidates[identity] = cells
        if len(candidates) != 1:
            raise ProjectionUnresolved('Table cell occurrence mapping is ambiguous or lossy')
        cells = next(iter(candidates.values()))
        for token, (_, origins) in zip(inlines, cells, strict=True):
            mapped[id(token)] = origins
    return mapped


def _ordered_marker(token, lines, starts, claimed):
    if token.map is None:
        raise ProjectionUnresolved('Ordered item has no source line')
    line = token.map[0]
    expected = token.info
    matches = []
    for match in re.finditer(r'([0-9]{1,9})([.)])(?=[ \t]|$)', lines[line]):
        if ((line, match.start()) in claimed or not _PREFIX.fullmatch(lines[line][:match.start()])
                or match.group(2) != token.markup):
            continue
        if expected and (not expected.isascii() or not expected.isdigit()
                         or int(match.group(1)) != int(expected)):
            continue
        matches.append(match)
    if not matches:
        raise ProjectionUnresolved('Original ordered marker cannot be recovered')
    match = matches[0]
    claimed.add((line, match.start()))
    return match.group(), [[starts[line] + i] for i in range(match.start(), match.end())]


def project_markdown(raw):
    """Return fixed content view and raw Unicode spans, or a lossless fallback.

    The native string remains authoritative. A fallback is never eligible for
    primary content-view scoring, though its native-literal score remains valid.
    """
    if not isinstance(raw, str):
        raise TypeError('Observed native Markdown must be a string')
    native_hash = hashlib.sha256(raw.encode('utf-8')).hexdigest()
    metadata = []
    try:
        parser = _parser()
        source, source_maps = _source(raw)
        if '\x00' in raw:
            metadata.append({'kind': 'commonmark_nul_replacement',
                             'raw_spans': _spans(i for i, char in enumerate(raw) if char == '\x00'),
                             'replacement': '\ufffd', 'native_literal_unchanged': True})
        lines, starts, cursor = source.split('\n'), [], 0
        for line in lines:
            starts.append(cursor)
            cursor += len(line) + 1
        env = {}
        tokens = parser.parse(source, env)
        output, characters, lists, claimed = [], [], [], set()

        def raw_indices(parser_indices):
            if any(type(i) is not int or not 0 <= i < len(source_maps) for i in parser_indices):
                raise ProjectionUnresolved('Source coordinate outside native input')
            return sorted({i for position in parser_indices for i in source_maps[position]})

        def emit(text, maps):
            if len(text) != len(maps):
                raise ProjectionUnresolved('Projected character/map cardinality differs')
            output.append(text)
            for origins in maps:
                indices = raw_indices(origins)
                characters.append({'raw_spans': _spans(indices), 'synthetic_separator': not indices})

        def separator():
            emit('\n', [[]])

        def inline(token, maps):
            text, local_maps, details = _inline_content(parser, token.content, env)
            translated = []
            for origins in local_maps:
                if any(not 0 <= i < len(maps) for i in origins):
                    raise ProjectionUnresolved('Inline coordinate outside block')
                translated.append(sorted({p for i in origins for p in maps[i]}))
            emit(text, translated)
            for item in details:
                start, end = item.pop('source_interval')
                indices = raw_indices({p for i in range(start, end) for p in maps[i]})
                metadata.append({**item, 'raw_spans': _spans(indices)})

        def block_indices(token):
            if token.map is None:
                raise ProjectionUnresolved('Block has no declared source range')
            start, end = token.map
            a = starts[start] if start < len(starts) else len(source)
            b = starts[end] if end < len(starts) else len(source)
            return range(a, b)

        wrappers = {'heading_open', 'heading_close', 'paragraph_open', 'paragraph_close',
                    'blockquote_open', 'blockquote_close', 'list_item_close'}
        index = 0
        while index < len(tokens):
            token = tokens[index]
            kind = token.type
            if kind == 'table_open':
                end = index + 1
                while end < len(tokens) and tokens[end].type != 'table_close':
                    end += 1
                if end == len(tokens):
                    raise ProjectionUnresolved('Unclosed native table')
                group = tokens[index:end + 1]
                maps = _table_maps(group, lines, starts)
                for cell in group:
                    if cell.type == 'inline':
                        inline(cell, maps[id(cell)])
                        separator()
                separator()
                index = end + 1
                continue
            if kind in {'ordered_list_open', 'bullet_list_open'}:
                lists.append(kind == 'ordered_list_open')
            elif kind in {'ordered_list_close', 'bullet_list_close'}:
                if not lists:
                    raise ProjectionUnresolved('Unbalanced list source')
                lists.pop()
                separator()
            elif kind == 'list_item_open':
                if lists and lists[-1]:
                    marker, maps = _ordered_marker(token, lines, starts, claimed)
                    emit(marker, maps)
                    separator()
            elif kind == 'inline':
                maps = _line_maps(token.content, token.map, source, lines, starts)
                inline(token, maps)
            elif kind in {'fence', 'code_block'}:
                maps = _line_maps(token.content, token.map, source, lines, starts, fence=kind == 'fence')
                emit(token.content, maps)
                separator()
            elif kind == 'html_block':
                raw_positions = raw_indices(block_indices(token))
                if _only_comments(token.content):
                    metadata.append({'kind': 'comment_omitted', 'raw_spans': _spans(raw_positions)})
                elif token.content.lstrip().startswith('<!--'):
                    raise ProjectionUnresolved('Mixed comment block may contain visible source text')
                else:
                    maps = _line_maps(token.content, token.map, source, lines, starts)
                    emit(token.content, maps)
                    metadata.append({'kind': 'unhandled_markup', 'raw_spans': _spans(raw_positions)})
                separator()
            elif kind == 'hr':
                metadata.append({'kind': 'horizontal_rule_omitted',
                                 'raw_spans': _spans(raw_indices(block_indices(token)))})
                separator()
            elif kind in wrappers:
                if kind.endswith('_close'):
                    separator()
            else:
                raise ProjectionUnresolved('Unsupported block token: ' + kind)
            index += 1
        result = ''.join(output)
        if len(result) != len(characters):
            raise ProjectionUnresolved('Final projection cardinality differs')
        used = {i for item in characters for a, b in item['raw_spans'] for i in range(a, b)}
        omitted = _spans(set(range(len(raw))) - used)
        if env.get('references'):
            metadata.append({'kind': 'reference_definitions_omitted', 'count': len(env['references'])})
        return {'status': 'resolved', 'primary_eligible': True, 'text': result,
                'characters': characters, 'omitted_raw_spans': omitted, 'metadata': metadata,
                'parser_version': PARSER_VERSION, 'native_utf8_sha256': native_hash,
                'coordinate_system': 'native_unicode_code_points_zero_based_half_open',
                'native_literal_preserved_by_caller_required': True}
    except ProjectionUnresolved as exc:
        return {'status': 'unresolved_native_literal_fallback', 'primary_eligible': False,
                'text': raw, 'characters': [{'raw_spans': [[i, i + 1]], 'synthetic_separator': False}
                                          for i in range(len(raw))],
                'omitted_raw_spans': [], 'metadata': [{'kind': 'projection_unresolved', 'reason': str(exc)}],
                'parser_version': PARSER_VERSION, 'native_utf8_sha256': native_hash,
                'coordinate_system': 'native_unicode_code_points_zero_based_half_open',
                'native_literal_preserved_by_caller_required': True}


def project_plain(raw):
    """Preserve observed plain text literally, including Markdown-like symbols."""
    if not isinstance(raw, str):
        raise TypeError('Observed native plain text must be a string')
    native_hash = hashlib.sha256(raw.encode('utf-8')).hexdigest()
    return {'status': 'resolved', 'primary_eligible': True, 'text': raw,
            'characters': [{'raw_spans': [[i, i + 1]], 'synthetic_separator': False}
                           for i in range(len(raw))],
            'omitted_raw_spans': [], 'metadata': [], 'parser_version': None,
            'native_utf8_sha256': native_hash,
            'coordinate_system': 'native_unicode_code_points_zero_based_half_open',
            'native_literal_preserved_by_caller_required': True}


def project_content(raw, *, syntax):
    """Compose the fixed syntax projection and NFC/whitespace provenance maps.

    Callers select syntax from the extractor's frozen output contract, never by
    detecting which rendering produces a better score. Returned normalized
    indices are distinct from projected and native Unicode coordinates.
    """
    if syntax not in ('plain', 'markdown'):
        raise ValueError('Explicit plain or markdown syntax is required')
    projection = project_plain(raw) if syntax == 'plain' else project_markdown(raw)
    normalized = normalize_with_spans(projection['text'])

    def native_origins(projected_spans):
        return {i for a, b in projected_spans for position in range(a, b)
                for start, end in projection['characters'][position]['raw_spans']
                for i in range(start, end)}

    characters = []
    for item in normalized['characters']:
        spans = item['raw_spans']
        origins = native_origins(spans)
        characters.append({'normalized_index': item['normalized_index'],
                           'projected_spans': spans, 'raw_spans': _spans(origins),
                           'synthetic_separator': not origins,
                           'includes_synthetic_separator': any(
                               projection['characters'][i]['synthetic_separator']
                               for a, b in spans for i in range(a, b))})
    removed = [{**item, 'projected_spans': item['raw_spans'],
                'raw_spans': _spans(native_origins(item['raw_spans']))}
               for item in normalized['removed']]
    used = {i for item in characters for a, b in item['raw_spans'] for i in range(a, b)}
    return {**projection, 'syntax': syntax, 'normalized': {
        'text': normalized['text'], 'normalization': normalized['normalization'],
        'unicode_database_version': normalized['unicode_database_version'],
        'characters': characters, 'removed': removed,
        'omitted_raw_spans': _spans(set(range(len(raw))) - used),
        'coordinate_system': 'normalized_indices_with_projected_and_native_unicode_spans'}}
