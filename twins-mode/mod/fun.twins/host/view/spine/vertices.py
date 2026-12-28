"""Decode and deform bone-weighted vertices shared by meshes, masks and paths."""


def world_points(vertices, weighted, transform, bones, offsets):
    if not weighted:
        if not offsets:
            return [transform.point(x, y) for x, y in vertices]
        return [
            transform.point(x + offsets.get(2 * i, 0), y + offsets.get(2 * i + 1, 0))
            for i, (x, y) in enumerate(vertices)
        ]
    result = []
    shift = 0
    for weights in vertices:
        wx = wy = 0.0
        for index, x, y, weight in weights:
            a, b = bones[index].point(x + offsets.get(shift, 0), y + offsets.get(shift + 1, 0))
            wx += weight * a
            wy += weight * b
            shift += 2
        result.append((wx, wy))
    return result


def unpack_vertices(values, n, bone_count):
    if n <= 0 or n > 65535:
        raise ValueError("顶点数量超出范围")
    if len(values) == n * 2:
        return list(zip(values[::2], values[1::2])), False
    i = 0
    groups = []
    for _ in range(n):
        count = int(values[i])
        i += 1
        if not 0 < count <= bone_count:
            raise ValueError("网格骨骼权重数量错误")
        group = []
        for _ in range(count):
            index, x, y, weight = values[i : i + 4]
            if not 0 <= index < bone_count or index != int(index):
                raise ValueError("网格引用了不存在的骨骼")
            group.append((int(index), x, y, weight))
            i += 4
        groups.append(group)
    if i != len(values):
        raise ValueError("网格顶点信息不完整")
    return groups, True
