"""校正拟合纯函数的边界测试：`python tests/test_calibration.py`。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from domain.calibration import apply_calibration, fit_calibration


def expect_error(fn, needle):
    try:
        fn()
    except ValueError as exc:
        assert needle in str(exc), str(exc)
        return
    raise AssertionError(f'应抛出包含 {needle!r} 的 ValueError')


def main():
    # 少于三个样本
    expect_error(lambda: fit_calibration([{'measured': 1, 'standard': 1},
                                          {'measured': 2, 'standard': 2}]), '3 个')
    # 三个样本但标准长度只有两种
    expect_error(lambda: fit_calibration([{'measured': 100, 'standard': 100},
                                          {'measured': 110, 'standard': 110},
                                          {'measured': 120, 'standard': 110}]), '3 种')
    # 实测无离散度
    expect_error(lambda: fit_calibration([{'measured': 100, 'standard': 100},
                                          {'measured': 100, 'standard': 110},
                                          {'measured': 100, 'standard': 120}]), '离散度')
    # 非正数
    expect_error(lambda: fit_calibration([{'measured': 0, 'standard': 100},
                                          {'measured': 100, 'standard': 110},
                                          {'measured': 200, 'standard': 120}]), '正数')

    # 精确线性 y = 1.02x - 1
    fit = fit_calibration([{'measured': 100, 'standard': 101},
                           {'measured': 200, 'standard': 203},
                           {'measured': 300, 'standard': 305}])
    assert abs(fit['slope'] - 1.02) < 1e-12 and abs(fit['intercept'] + 1.0) < 1e-12

    # 带噪声最小二乘：斜率接近 2，均值点在线上
    fit2 = fit_calibration([{'measured': 1, 'standard': 2.1},
                            {'measured': 2, 'standard': 3.9},
                            {'measured': 3, 'standard': 6.2},
                            {'measured': 4, 'standard': 7.8}])
    assert 1.9 < fit2['slope'] < 2.1
    assert abs((fit2['slope'] * 2.5 + fit2['intercept']) - 5.0) < 1e-12

    # 应用校正
    assert abs(apply_calibration(200, fit['slope'], fit['intercept']) - 203.0) < 1e-12
    expect_error(lambda: apply_calibration(-500, fit['slope'], fit['intercept']), '越界')

    print('校正拟合边界断言通过')


if __name__ == '__main__':
    main()
