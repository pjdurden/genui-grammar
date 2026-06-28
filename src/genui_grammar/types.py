from dataclasses import dataclass
from enum import Enum


class PropKind(str, Enum):
    STRING = "string"
    NUMBER = "number"
    BOOL = "bool"
    ENUM = "enum"
    ACTION = "action"
    CHILDREN = "children"


@dataclass(frozen=True)
class Prop:
    name: str
    kind: PropKind
    values: tuple[str, ...] = ()
    required: bool = True


@dataclass(frozen=True)
class Component:
    name: str
    props: tuple[Prop, ...]

    def get(self, prop_name: str) -> "Prop | None":
        for p in self.props:
            if p.name == prop_name:
                return p
        return None

    def children_prop(self) -> "Prop | None":
        for p in self.props:
            if p.kind == PropKind.CHILDREN:
                return p
        return None


@dataclass(frozen=True)
class Manifest:
    components: tuple[Component, ...]
    max_depth: int = 5

    def get(self, name: str) -> "Component | None":
        for c in self.components:
            if c.name == name:
                return c
        return None
