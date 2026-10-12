# encoding=utf-8
"""Parser 注册表：通过 key 查找并实例化对应的 Parser。

使用方式：
    from .registry import register, get_parser

    @register
    class MyParser(BaseParser):
        key = "my_source"
        ...

    parser = get_parser("my_source", subset="foo", options={"emit": "sequence"})
"""

_PARSERS = {}


def register(cls):
    """装饰器：把 Parser 类注册到全局表。"""
    key = getattr(cls, "key", None)
    if not key:
        raise ValueError("Parser class {0} has no 'key' attribute".format(cls.__name__))
    if key in _PARSERS:
        raise ValueError("Parser key {0!r} already registered".format(key))
    _PARSERS[key] = cls
    return cls


def get_parser_class(key):
    """按 key 取 Parser 类（未实例化）。"""
    if key not in _PARSERS:
        raise KeyError("unknown parser key {0!r}".format(key))
    return _PARSERS[key]


def get_parser(key, subset=None, options=None):
    """实例化一个 Parser。

    Args:
        key:    数据源 key
        subset: 覆盖 Parser.subset
        options: 传给 Parser.__init__(options=...)

    Returns:
        BaseParser 实例
    """
    cls = get_parser_class(key)
    return cls(subset=subset, options=options)


def list_parsers():
    """返回已注册的所有 key。"""
    return sorted(_PARSERS.keys())
