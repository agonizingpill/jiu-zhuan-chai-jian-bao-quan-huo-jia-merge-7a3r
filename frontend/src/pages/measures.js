        import {workspace} from '../workspace.js';
        import {el} from '../dom.js';

        const page = {
  "title": "量砖尺停用与校正",
  "module": "量具尺台账",
  "caption": "量具尺台账",
  "detail": "复核员标出偏尺后停用该尺，旧读数的未签候选自动作废；同尺量至少三种标准砖拟合校正关系，未合垛全部换算后才恢复试配。",
  "path": "/measures",
  "columns": [
    {
      "name": "code",
      "label": "尺号"
    },
    {
      "name": "label",
      "label": "量具名称"
    },
    {
      "name": "status",
      "label": "状态",
      "map": {"in_service": "在用", "suspended": "停用（待校正）"}
    },
    {
      "name": "slope",
      "label": "校正斜率"
    },
    {
      "name": "intercept",
      "label": "校正截距"
    },
    {
      "name": "calibration_seq",
      "label": "校正版次"
    }
  ],
  "layout": "split",
  "view": "grid",
  "actions": [
    {
      "name": "register_measure",
      "label": "登记量砖尺",
      "path": "/measures/register",
      "fields": [
        {
          "name": "code",
          "label": "尺号",
          "kind": "text",
          "initial": "RULER-2"
        },
        {
          "name": "label",
          "label": "量具名称",
          "kind": "text",
          "initial": "堆场备用尺"
        }
      ],
      "help": "新尺未校正时按原始读数入账（斜率 1、截距 0）。",
      "roles": [
        "operator",
        "reviewer"
      ],
      "success": "已写入"
    },
    {
      "name": "flag_measure",
      "label": "标出偏尺并停用",
      "path": "/measures/flag-bias",
      "fields": [
        {
          "name": "measure",
          "label": "尺号",
          "kind": "text",
          "initial": "RULER-1"
        }
      ],
      "help": "停用该尺读数；引用该尺的未签试配候选全部作废。",
      "roles": [
        "reviewer"
      ],
      "success": "已停用"
    },
    {
      "name": "calibrate_measure",
      "label": "标准砖校正拟合",
      "path": "/measures/calibrate",
      "fields": [
        {
          "name": "code",
          "label": "校正单号",
          "kind": "text",
          "initial": "CAL-2"
        },
        {
          "name": "measure",
          "label": "尺号",
          "kind": "text",
          "initial": "RULER-1"
        },
        {
          "name": "samples",
          "label": "标准砖实测/标准长度（至少三种）",
          "kind": "json",
          "initial": [
            {"measured": 100, "standard": 101},
            {"measured": 200, "standard": 203},
            {"measured": 300, "standard": 305}
          ]
        }
      ],
      "help": "按实测与标准长度最小二乘拟合；成功后该尺未合垛读数全部换算并恢复试配，重复提交同单号不重复改数。",
      "roles": [
        "reviewer"
      ],
      "success": "已校正"
    }
  ]
};

        export const {title} = page;
        export const key = "measures";
        export async function render(root, role) {
          await workspace(root, role, page);

        }
