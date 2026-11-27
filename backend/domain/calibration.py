"""量砖尺校正关系拟合。

用同一把尺对至少三种已知长度的标准砖实测，按实测 x 与标准长度 y 拟合
线性校正关系 y = slope * x + intercept（普通最小二乘）。仅使用标准库，
拟合失败抛 ValueError，由调用方回滚整笔事务，保证重试不重复改数。
"""

MIN_DISTINCT_STANDARDS = 3


def fit_calibration(samples):
    points = _normalize(samples)
    n = len(points)
    mean_x = sum(x for x, _ in points) / n
    mean_y = sum(y for _, y in points) / n
    var_x = sum((x - mean_x) ** 2 for x, _ in points)
    if var_x <= 0:
        raise ValueError('实测读数没有离散度，无法拟合校正关系')
    cov_xy = sum((x - mean_x) * (y - mean_y) for x, y in points)
    slope = cov_xy / var_x
    intercept = mean_y - slope * mean_x
    if not (slope > 0) or not _finite(slope) or not _finite(intercept):
        raise ValueError('拟合出的校正关系不成立，请复核标准砖读数')
    return {'slope': slope, 'intercept': intercept}


def apply_calibration(raw_length, slope, intercept):
    corrected = slope * raw_length + intercept
    if not _finite(corrected) or corrected <= 0:
        raise ValueError('校正后的砖长越界，请复核该尺校正关系')
    return corrected


def _normalize(samples):
    if not isinstance(samples, list) or len(samples) < MIN_DISTINCT_STANDARDS:
        raise ValueError(f'至少需要 {MIN_DISTINCT_STANDARDS} 个标准砖实测样本')
    points = []
    standards = set()
    for item in samples:
        if not isinstance(item, dict):
            raise ValueError('校正样本必须包含 measured 与 standard 两个长度')
        try:
            measured = float(item['measured'])
            standard = float(item['standard'])
        except (KeyError, TypeError, ValueError):
            raise ValueError('校正样本必须包含 measured 与 standard 两个长度')
        if not (_finite(measured) and measured > 0 and _finite(standard) and standard > 0):
            raise ValueError('标准砖长度必须为正数')
        points.append((measured, standard))
        standards.add(standard)
    if len(standards) < MIN_DISTINCT_STANDARDS:
        raise ValueError(f'至少需要 {MIN_DISTINCT_STANDARDS} 种不同的标准砖长度')
    return points


def _finite(value):
    return value == value and value not in (float('inf'), float('-inf'))
