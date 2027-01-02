# KnowledgeRadar 工具参考（自动生成）

来源：入口中立的类型化应用合同。禁止手改；MCP可能包result，表中是解包后的业务合同。
错误信封独立列出；CLI按需暴露同源能力。

合同指纹：`a121657ef866ff3e58ab24e54afcfe794b7800d48ff4a0a93807ed3176faaaec`

## advance_research_candidate

回写已选择候选的详情、核验、反例或退化阶段。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "candidate_id": {
        "description": "候选池返回的 candidate_id。",
        "title": "Candidate Id",
        "type": "string"
      },
      "evidence_receipt_ids": {
        "default": [],
        "description": "支撑本次升阶的已返回 research_receipt IDs。详情、身份、交叉核验、反例和退化阶段必须提供。",
        "items": {
          "type": "string"
        },
        "title": "Evidence Receipt Ids",
        "type": "array"
      },
      "independence_rationale": {
        "default": "",
        "description": "单一权威来源足以支持 cross_checked 时的低基数独立性理由；否则 cross_checked 需要至少两个回执。",
        "title": "Independence Rationale",
        "type": "string"
      },
      "outcome": {
        "default": "",
        "description": "低基数结果标签；不要填写 URL、原文或账号信息。",
        "title": "Outcome",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "description": "kr_research 返回的研究任务 ID。",
        "title": "Research Task Id",
        "type": "string"
      },
      "stage": {
        "description": "候选当前证据阶段。",
        "enum": [
          "selected",
          "deferred",
          "detail_extracted",
          "identity_checked",
          "cross_checked",
          "counterevidence",
          "degraded_or_blocked"
        ],
        "title": "Stage",
        "type": "string"
      },
      "tool": {
        "default": "",
        "description": "产生该阶段的工具或方法。",
        "title": "Tool",
        "type": "string"
      }
    },
    "required": [
      "research_task_id",
      "candidate_id",
      "stage"
    ],
    "title": "advance_research_candidateArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## analyze_decision_logs

汇总最近详情提取决策日志。

返回路由、证据、错误、平台稳定性和少量失败样例。
只读；不修改阈值、不重跑抓取，也不触发多模态处理。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "additionalProperties": false,
    "properties": {
      "compact": {
        "default": false,
        "description": "为 true 时只返回聚合摘要和少量错误样例。",
        "title": "Compact",
        "type": "boolean"
      },
      "limit": {
        "default": 50,
        "description": "读取最近决策日志条数。",
        "maximum": 500,
        "minimum": 1,
        "title": "Limit",
        "type": "integer"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      }
    },
    "title": "analyze_decision_logsArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## control_task

显式取消或恢复已接受任务；不与状态查询混用，恢复沿原费用幂等范围。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "additionalProperties": false,
    "properties": {
      "action": {
        "enum": [
          "cancel",
          "resume"
        ],
        "title": "Action",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "task_id": {
        "description": "后台任务返回的固定ID。",
        "title": "Task Id",
        "type": "string"
      },
      "timeout_s": {
        "anyOf": [
          {
            "maximum": 3600,
            "minimum": 1,
            "type": "number"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "仅resume使用：显式设置本次重试有效执行预算（不含排队），例如长视频从180秒增至900秒。省略沿原期限，不自动延长。",
        "title": "Timeout S"
      }
    },
    "required": [
      "task_id",
      "action"
    ],
    "title": "control_taskArguments",
    "type": "object"
  },
  "output": {
    "$defs": {
      "EvidenceReference": {
        "additionalProperties": true,
        "properties": {
          "captured_at": {
            "anyOf": [
              {
                "type": "number"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Captured At"
          },
          "kind": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Kind"
          },
          "source_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Source Id"
          },
          "version_id": {
            "minLength": 1,
            "title": "Version Id",
            "type": "string"
          }
        },
        "required": [
          "version_id"
        ],
        "title": "EvidenceReference",
        "type": "object"
      }
    },
    "additionalProperties": true,
    "properties": {
      "accepted": {
        "anyOf": [
          {
            "type": "boolean"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Accepted"
      },
      "content_coverage": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Content Coverage"
      },
      "error": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Error"
      },
      "evidence_assets": {
        "anyOf": [
          {
            "items": {
              "$ref": "#/$defs/EvidenceReference"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Evidence Assets"
      },
      "pending": {
        "anyOf": [
          {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Pending"
      },
      "result": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Result"
      },
      "status": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Status"
      },
      "task": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Task"
      },
      "task_id": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Task Id"
      },
      "tasks": {
        "anyOf": [
          {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Tasks"
      },
      "terminal": {
        "anyOf": [
          {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Terminal"
      }
    },
    "title": "TaskStatusResult",
    "type": "object"
  }
}
```

## extract_dynamic_page

浏览器渲染网页正文抽取。

返回普通开放网页在浏览器渲染后的正文、标题、抽取器、时间和错误字段。
启动浏览器成本较高；登录、验证码和付费墙内容可能失败。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "description": "可选的 kr_research 任务 ID；提供后返回 research_receipt。",
        "title": "Research Task Id",
        "type": "string"
      },
      "timeout": {
        "default": 25.0,
        "description": "页面加载和抽取超时秒数。",
        "maximum": 120,
        "minimum": 1,
        "title": "Timeout",
        "type": "number"
      },
      "url": {
        "description": "http/https URL。返回浏览器渲染后的正文抽取结果。",
        "format": "uri",
        "title": "Url",
        "type": "string"
      },
      "wait_ms": {
        "default": 3000,
        "description": "DOM 加载后的额外等待毫秒数。",
        "maximum": 15000,
        "minimum": 0,
        "title": "Wait Ms",
        "type": "integer"
      }
    },
    "required": [
      "url"
    ],
    "title": "extract_dynamic_pageArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## extract_web_page

开放网页正文抽取。

返回普通开放网页的干净 Markdown 正文、标题、抽取器、时间和错误字段。
仅支持 http/https；登录、验证码、付费墙或强动态页面可能失败。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "description": "可选的 kr_research 任务 ID；提供后返回 research_receipt。",
        "title": "Research Task Id",
        "type": "string"
      },
      "timeout": {
        "default": 20.0,
        "description": "单次请求超时秒数。",
        "maximum": 60,
        "minimum": 1,
        "title": "Timeout",
        "type": "number"
      },
      "url": {
        "description": "http/https URL。返回清洗后的 title/content/content_format/collector 等字段。",
        "format": "uri",
        "title": "Url",
        "type": "string"
      },
      "use_jina": {
        "default": true,
        "description": "为 true 时允许外部 Reader 服务参与抽取；为 false 时只用本地静态抽取。",
        "title": "Use Jina",
        "type": "boolean"
      }
    },
    "required": [
      "url"
    ],
    "title": "extract_web_pageArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## finalize_research_task

记录深研完成状态；不规定模型应该用哪些工具或来源。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "CommentExcerpt": {
        "additionalProperties": false,
        "properties": {
          "by_creator": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "By Creator"
          },
          "comment_id": {
            "pattern": "^[A-Za-z0-9_-]{1,100}$",
            "title": "Comment Id",
            "type": "string"
          },
          "kind": {
            "const": "comment",
            "title": "Kind",
            "type": "string"
          },
          "parent_comment_id": {
            "anyOf": [
              {
                "pattern": "^[A-Za-z0-9_-]{1,100}$",
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Parent Comment Id"
          },
          "pinned": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Pinned"
          }
        },
        "required": [
          "kind",
          "comment_id"
        ],
        "title": "CommentExcerpt",
        "type": "object"
      },
      "DeliveryOptions": {
        "additionalProperties": false,
        "properties": {
          "batch_ids": {
            "items": {
              "type": "string"
            },
            "maxItems": 1000,
            "title": "Batch Ids",
            "type": "array"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "findings": {
            "items": {
              "$ref": "#/$defs/ResearchFinding"
            },
            "title": "Findings",
            "type": "array"
          },
          "previous_version": {
            "default": "",
            "maxLength": 48,
            "title": "Previous Version",
            "type": "string"
          },
          "result_state": {
            "enum": [
              "completed",
              "partial",
              "cancelled",
              "no_result"
            ],
            "title": "Result State",
            "type": "string"
          },
          "sources": {
            "items": {
              "anyOf": [
                {
                  "$ref": "#/$defs/IntakeSource"
                },
                {
                  "$ref": "#/$defs/MediaExcerpt"
                }
              ]
            },
            "title": "Sources",
            "type": "array"
          },
          "tools": {
            "items": {
              "type": "string"
            },
            "title": "Tools",
            "type": "array"
          },
          "version": {
            "default": "final",
            "maxLength": 48,
            "minLength": 1,
            "title": "Version",
            "type": "string"
          }
        },
        "required": [
          "result_state"
        ],
        "title": "DeliveryOptions",
        "type": "object"
      },
      "EcologyOutcome": {
        "additionalProperties": false,
        "properties": {
          "claim_gap_ids": {
            "items": {
              "type": "string"
            },
            "title": "Claim Gap Ids",
            "type": "array"
          },
          "outcome": {
            "enum": [
              "used",
              "strategic_skip",
              "blocked",
              "not_relevant",
              "not_reached"
            ],
            "title": "Outcome",
            "type": "string"
          },
          "reason": {
            "default": "",
            "title": "Reason",
            "type": "string"
          },
          "receipt_ids": {
            "items": {
              "type": "string"
            },
            "title": "Receipt Ids",
            "type": "array"
          },
          "reopen_condition": {
            "default": "",
            "title": "Reopen Condition",
            "type": "string"
          },
          "source_ecology": {
            "title": "Source Ecology",
            "type": "string"
          }
        },
        "required": [
          "source_ecology",
          "outcome"
        ],
        "title": "EcologyOutcome",
        "type": "object"
      },
      "ImageExcerpt": {
        "additionalProperties": false,
        "properties": {
          "image_count": {
            "anyOf": [
              {
                "exclusiveMinimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Image Count"
          },
          "image_index": {
            "description": "原图顺序，从 0 开始。",
            "minimum": 0,
            "title": "Image Index",
            "type": "integer"
          },
          "kind": {
            "const": "image",
            "title": "Kind",
            "type": "string"
          }
        },
        "required": [
          "kind",
          "image_index"
        ],
        "title": "ImageExcerpt",
        "type": "object"
      },
      "IntakeSource": {
        "additionalProperties": false,
        "description": "One exportable source as observed by the producer; intake never refetches it.",
        "properties": {
          "coverage": {
            "enum": [
              "link_only",
              "excerpt",
              "document_text"
            ],
            "title": "Coverage",
            "type": "string"
          },
          "reference": {
            "maxLength": 500,
            "minLength": 1,
            "title": "Reference",
            "type": "string"
          },
          "text": {
            "default": "",
            "maxLength": 2097152,
            "title": "Text",
            "type": "string"
          },
          "title": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Title",
            "type": "string"
          },
          "url": {
            "default": "",
            "maxLength": 2000,
            "title": "Url",
            "type": "string"
          }
        },
        "required": [
          "title",
          "reference",
          "coverage"
        ],
        "title": "IntakeSource",
        "type": "object"
      },
      "MediaExcerpt": {
        "additionalProperties": false,
        "description": "One observed fragment, not a claim that the entire work was read.",
        "properties": {
          "coverage": {
            "const": "excerpt",
            "title": "Coverage",
            "type": "string"
          },
          "media": {
            "anyOf": [
              {
                "$ref": "#/$defs/TimedExcerpt"
              },
              {
                "$ref": "#/$defs/ImageExcerpt"
              },
              {
                "$ref": "#/$defs/CommentExcerpt"
              }
            ],
            "title": "Media"
          },
          "reference": {
            "maxLength": 500,
            "minLength": 1,
            "title": "Reference",
            "type": "string"
          },
          "text": {
            "default": "",
            "maxLength": 2097152,
            "title": "Text",
            "type": "string"
          },
          "title": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Title",
            "type": "string"
          },
          "url": {
            "description": "作品原页，不传临时播放地址。",
            "maxLength": 2000,
            "minLength": 1,
            "title": "Url",
            "type": "string"
          }
        },
        "required": [
          "title",
          "reference",
          "url",
          "coverage",
          "media"
        ],
        "title": "MediaExcerpt",
        "type": "object"
      },
      "ResearchClaim": {
        "additionalProperties": false,
        "properties": {
          "claim": {
            "title": "Claim",
            "type": "string"
          },
          "id": {
            "title": "Id",
            "type": "string"
          },
          "importance": {
            "default": "medium",
            "enum": [
              "critical",
              "high",
              "medium",
              "low"
            ],
            "title": "Importance",
            "type": "string"
          },
          "supporting_evidence_ids": {
            "items": {
              "type": "string"
            },
            "title": "Supporting Evidence Ids",
            "type": "array"
          },
          "supporting_receipt_ids": {
            "items": {
              "type": "string"
            },
            "title": "Supporting Receipt Ids",
            "type": "array"
          }
        },
        "required": [
          "id",
          "claim"
        ],
        "title": "ResearchClaim",
        "type": "object"
      },
      "ResearchFinding": {
        "additionalProperties": false,
        "properties": {
          "agent_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Agent Id",
            "type": "string"
          },
          "decision": {
            "default": "unresolved",
            "enum": [
              "adopt",
              "reject",
              "narrow",
              "withdrawn",
              "unresolved",
              "not_applicable"
            ],
            "title": "Decision",
            "type": "string"
          },
          "draft_sha256": {
            "default": "",
            "pattern": "^(?:[a-f0-9]{64})?$",
            "title": "Draft Sha256",
            "type": "string"
          },
          "observation": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Observation",
            "type": "string"
          },
          "phase": {
            "enum": [
              "plan",
              "evidence",
              "draft",
              "unavailable"
            ],
            "title": "Phase",
            "type": "string"
          },
          "rationale": {
            "default": "",
            "maxLength": 1000,
            "title": "Rationale",
            "type": "string"
          },
          "reference": {
            "default": "",
            "maxLength": 500,
            "title": "Reference",
            "type": "string"
          },
          "role": {
            "enum": [
              "check",
              "reviewer"
            ],
            "title": "Role",
            "type": "string"
          }
        },
        "required": [
          "role",
          "agent_id",
          "phase",
          "observation"
        ],
        "title": "ResearchFinding",
        "type": "object"
      },
      "TimedExcerpt": {
        "additionalProperties": false,
        "properties": {
          "end_s": {
            "minimum": 0,
            "title": "End S",
            "type": "number"
          },
          "kind": {
            "enum": [
              "speech",
              "subtitle",
              "frame"
            ],
            "title": "Kind",
            "type": "string"
          },
          "start_s": {
            "minimum": 0,
            "title": "Start S",
            "type": "number"
          }
        },
        "required": [
          "kind",
          "start_s",
          "end_s"
        ],
        "title": "TimedExcerpt",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "delivery": {
        "anyOf": [
          {
            "$ref": "#/$defs/DeliveryOptions"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "同任务单次交付：作者结果、来源、审查意见与主研决定。仅提供可导出的材料。"
      },
      "ecology_outcomes": {
        "description": "每个 considered source ecology 的 outcome（used/strategic_skip/blocked/not_relevant/not_reached）、原因、receipt_ids；战略跳过/不相关还须 claim_gap_ids 和 reopen_condition。",
        "items": {
          "$ref": "#/$defs/EcologyOutcome"
        },
        "title": "Ecology Outcomes",
        "type": "array"
      },
      "evidence_path": {
        "default": "",
        "description": "可选证据sidecar路径。",
        "title": "Evidence Path",
        "type": "string"
      },
      "key_claims": {
        "description": "关键主张及 supporting_evidence_ids、supporting_receipt_ids；高重要性主张缺少真实回执支持会记录 recorded_with_gaps。",
        "items": {
          "$ref": "#/$defs/ResearchClaim"
        },
        "title": "Key Claims",
        "type": "array"
      },
      "quality_receipt_path": {
        "default": "",
        "description": "可选哈希绑定质量回执，不作为交卷许可。",
        "title": "Quality Receipt Path",
        "type": "string"
      },
      "quality_status": {
        "default": "",
        "description": "可选报告检查观察，与Agent停止决定分开；未检查保持unknown。",
        "title": "Quality Status",
        "type": "string"
      },
      "report_path": {
        "default": "",
        "description": "所属项目已授权本地根中的最终 Markdown 文件，保留精确正文。",
        "title": "Report Path",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_task_id": {
        "description": "kr_research 返回的研究任务 ID。",
        "title": "Research Task Id",
        "type": "string"
      },
      "stop_rationale": {
        "description": "模型自主停止的证据边际收益/边界理由。",
        "title": "Stop Rationale",
        "type": "string"
      },
      "summary_text": {
        "default": "",
        "description": "没有本地报告时提交作者的实际收尾总结，可简述取消或无结果。",
        "maxLength": 2097152,
        "title": "Summary Text",
        "type": "string"
      },
      "transcript_status": {
        "default": "unavailable",
        "description": "Codex transcript 可见性，如 available、partial 或 unavailable。",
        "title": "Transcript Status",
        "type": "string"
      }
    },
    "required": [
      "research_task_id",
      "ecology_outcomes",
      "stop_rationale",
      "key_claims"
    ],
    "title": "finalize_research_taskArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## get_capabilities

返回 KnowledgeRadar 当前 MCP 工具和平台能力声明。

返回已注册工具、平台能力、运行时状态、provider 状态和策略摘要。
完整结果较大；summary=true 返回压缩版。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "additionalProperties": false,
    "properties": {
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "summary": {
        "default": true,
        "description": "默认短目录；false只用于完整诊断。",
        "title": "Summary",
        "type": "boolean"
      },
      "tool_name": {
        "default": "",
        "description": "按工具名展开当前注册的输入/输出schema与用途。",
        "title": "Tool Name",
        "type": "string"
      }
    },
    "title": "get_capabilitiesArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## get_content_detail

详情页正文抽取。

返回正文、标题、作者、发布时间、评论、字幕/转写线索、图片/视频处理结果、
证据字段、错误字段和后台任务引用。登录态、验证码、付费墙、反爬、
音视频处理和多媒体处理可能导致失败、降级或耗时增加。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "BiliPosition": {
        "additionalProperties": false,
        "properties": {
          "bvid": {
            "maxLength": 32,
            "title": "Bvid",
            "type": "string"
          },
          "next_root": {
            "anyOf": [
              {
                "maximum": 9223372036854775807,
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "title": "Next Root"
          },
          "order": {
            "enum": [
              "relevance",
              "time"
            ],
            "title": "Order",
            "type": "string"
          },
          "page_ids": {
            "items": {
              "pattern": "^[0-9]{1,24}$",
              "type": "string"
            },
            "maxItems": 100,
            "title": "Page Ids",
            "type": "array"
          },
          "page_size": {
            "anyOf": [
              {
                "maximum": 20,
                "minimum": 1,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Page Size"
          },
          "pending": {
            "items": {
              "$ref": "#/$defs/BiliReplyPosition"
            },
            "title": "Pending",
            "type": "array"
          },
          "pinned_ids": {
            "items": {
              "pattern": "^[0-9]{1,24}$",
              "type": "string"
            },
            "maxItems": 100,
            "title": "Pinned Ids",
            "type": "array"
          },
          "prior_count": {
            "minimum": 0,
            "title": "Prior Count",
            "type": "integer"
          },
          "seen_ids": {
            "items": {
              "pattern": "^[0-9]{1,24}$",
              "type": "string"
            },
            "title": "Seen Ids",
            "type": "array"
          }
        },
        "required": [
          "bvid",
          "order",
          "prior_count",
          "next_root",
          "pending"
        ],
        "title": "BiliPosition",
        "type": "object"
      },
      "BiliReplyPosition": {
        "additionalProperties": false,
        "properties": {
          "offset": {
            "maximum": 19,
            "minimum": 0,
            "title": "Offset",
            "type": "integer"
          },
          "page": {
            "maximum": 100000,
            "minimum": 1,
            "title": "Page",
            "type": "integer"
          },
          "read": {
            "minimum": 0,
            "title": "Read",
            "type": "integer"
          },
          "root": {
            "pattern": "^[0-9]{1,24}$",
            "title": "Root",
            "type": "string"
          },
          "total": {
            "maximum": 2147483647,
            "minimum": 1,
            "title": "Total",
            "type": "integer"
          }
        },
        "required": [
          "root",
          "total",
          "page",
          "offset",
          "read"
        ],
        "title": "BiliReplyPosition",
        "type": "object"
      },
      "CommentReadOptions": {
        "additionalProperties": false,
        "properties": {
          "bilibili_continue": {
            "anyOf": [
              {
                "$ref": "#/$defs/BiliPosition"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "仅B站，原样传回同视频同排序的 comments_metadata.continuation。只返回下一窗口，按评论ID合并。"
          },
          "include_images": {
            "default": true,
            "title": "Include Images",
            "type": "boolean"
          },
          "include_ocr": {
            "default": false,
            "title": "Include Ocr",
            "type": "boolean"
          },
          "include_transcript": {
            "default": false,
            "title": "Include Transcript",
            "type": "boolean"
          },
          "max_pages": {
            "default": 5,
            "minimum": 1,
            "title": "Max Pages",
            "type": "integer"
          },
          "media_limit": {
            "default": 20,
            "minimum": 1,
            "title": "Media Limit",
            "type": "integer"
          },
          "order": {
            "default": "relevance",
            "enum": [
              "relevance",
              "time"
            ],
            "title": "Order",
            "type": "string"
          },
          "query": {
            "default": "",
            "description": "本次研究问题/线索，用于可解释筛选；不是事实可信度。",
            "maxLength": 500,
            "title": "Query",
            "type": "string"
          },
          "reply_limit": {
            "default": 10,
            "minimum": 0,
            "title": "Reply Limit",
            "type": "integer"
          },
          "root_limit": {
            "default": 20,
            "minimum": 1,
            "title": "Root Limit",
            "type": "integer"
          },
          "total_limit": {
            "default": 100,
            "minimum": 1,
            "title": "Total Limit",
            "type": "integer"
          },
          "v2ex_offset": {
            "default": 0,
            "minimum": 0,
            "title": "V2Ex Offset",
            "type": "integer"
          },
          "v2ex_page": {
            "default": 1,
            "minimum": 1,
            "title": "V2Ex Page",
            "type": "integer"
          },
          "view_limit": {
            "default": 12,
            "maximum": 50,
            "minimum": 1,
            "title": "View Limit",
            "type": "integer"
          },
          "youtube_continue": {
            "anyOf": [
              {
                "$ref": "#/$defs/YouTubePosition"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "仅同一视频、排序，原样传回 comments_metadata.continuation。"
          }
        },
        "title": "CommentReadOptions",
        "type": "object"
      },
      "DocumentReadOptions": {
        "additionalProperties": false,
        "properties": {
          "include_ocr": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "false禁止云OCR；true也增强疑似缺正文页；未填只补空文字层。",
            "title": "Include Ocr"
          },
          "page_numbers": {
            "anyOf": [
              {
                "items": {
                  "type": "integer"
                },
                "type": "array"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "原件物理页号，从1开始；不填读全部预算内页面。",
            "title": "Page Numbers"
          },
          "storage_allowed": {
            "default": true,
            "description": "false禁止持久处理快照；本地读取仍需显式根目录授权。",
            "title": "Storage Allowed",
            "type": "boolean"
          }
        },
        "title": "DocumentReadOptions",
        "type": "object"
      },
      "GitHubReadOptions": {
        "additionalProperties": false,
        "description": "只指定对象范围，不暴露命令、账号或任意 API 请求。",
        "properties": {
          "comment_stream": {
            "default": "all",
            "enum": [
              "all",
              "issue_comments",
              "reviews",
              "review_comments"
            ],
            "title": "Comment Stream",
            "type": "string"
          },
          "kind": {
            "default": "auto",
            "enum": [
              "auto",
              "overview",
              "readme",
              "file",
              "tree",
              "issue",
              "pull_request"
            ],
            "title": "Kind",
            "type": "string"
          },
          "max_pages": {
            "default": 1,
            "description": "每个所选评论流最多读取的页数；返回下一页，绝不冒充全量。",
            "maximum": 10,
            "minimum": 1,
            "title": "Max Pages",
            "type": "integer"
          },
          "page": {
            "default": 1,
            "maximum": 10000,
            "minimum": 1,
            "title": "Page",
            "type": "integer"
          },
          "path": {
            "anyOf": [
              {
                "maxLength": 1000,
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "仓库相对文件/目录；不接受本机路径。",
            "title": "Path"
          },
          "per_page": {
            "default": 30,
            "maximum": 100,
            "minimum": 1,
            "title": "Per Page",
            "type": "integer"
          },
          "ref": {
            "default": "",
            "description": "分支、标签或commit；歧义URL须显式指定。请求执行后固定到commit。",
            "maxLength": 200,
            "title": "Ref",
            "type": "string"
          },
          "refresh": {
            "default": false,
            "description": "重新获取已固定提交的文件；任务恢复仍沿原commit与已完成页。",
            "title": "Refresh",
            "type": "boolean"
          }
        },
        "title": "GitHubReadOptions",
        "type": "object"
      },
      "MediaReadOptions": {
        "additionalProperties": false,
        "properties": {
          "frame_times_s": {
            "anyOf": [
              {
                "items": {
                  "type": "number"
                },
                "type": "array"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "明确疑点的秒位置；未填按全片增量采样。",
            "title": "Frame Times S"
          },
          "image_max_side": {
            "default": 640,
            "maximum": 1920,
            "minimum": 640,
            "title": "Image Max Side",
            "type": "integer"
          },
          "max_frames": {
            "default": 8,
            "maximum": 32,
            "minimum": 1,
            "title": "Max Frames",
            "type": "integer"
          },
          "sampling": {
            "default": "scene",
            "description": "分时段优先画面变化或均匀抽样。明确秒点优先。",
            "enum": [
              "scene",
              "uniform"
            ],
            "title": "Sampling",
            "type": "string"
          },
          "video_height": {
            "default": 480,
            "description": "明确需要细节时提高下载分辨率；下载大小保护不变。",
            "maximum": 1080,
            "minimum": 480,
            "title": "Video Height",
            "type": "integer"
          },
          "visual_output": {
            "default": "model",
            "description": "frames 只交本地抽帧供宿主看图；both 另做模型分析；model 保留原分析策略。",
            "enum": [
              "model",
              "frames",
              "both"
            ],
            "title": "Visual Output",
            "type": "string"
          }
        },
        "title": "MediaReadOptions",
        "type": "object"
      },
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      },
      "TaskLimitOptions": {
        "additionalProperties": false,
        "properties": {
          "overall_timeout_s": {
            "default": 86400,
            "description": "本次任务绝对授权期限，包含全部阶段。",
            "exclusiveMinimum": 0,
            "maximum": 604800,
            "title": "Overall Timeout S",
            "type": "number"
          },
          "progress_timeout_s": {
            "anyOf": [
              {
                "maximum": 3600,
                "minimum": 1,
                "type": "number"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "显式允许真实完成块进展续期；心跳不续期，始终受overall约束。",
            "title": "Progress Timeout S"
          },
          "queue_timeout_s": {
            "default": 3600,
            "description": "排队期限，不消耗执行预算。",
            "exclusiveMinimum": 0,
            "maximum": 604800,
            "title": "Queue Timeout S",
            "type": "number"
          },
          "user_wait_timeout_s": {
            "default": 86400,
            "description": "用户交互等待期限；不自动处理验证码。",
            "exclusiveMinimum": 0,
            "maximum": 604800,
            "title": "User Wait Timeout S",
            "type": "number"
          }
        },
        "title": "TaskLimitOptions",
        "type": "object"
      },
      "WechatReadOptions": {
        "additionalProperties": false,
        "properties": {
          "image_indexes": {
            "anyOf": [
              {
                "items": {
                  "minimum": 0,
                  "type": "integer"
                },
                "type": "array"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Image Indexes"
          },
          "include_attachments": {
            "default": false,
            "title": "Include Attachments",
            "type": "boolean"
          },
          "media_limit": {
            "default": 30,
            "minimum": 1,
            "title": "Media Limit",
            "type": "integer"
          },
          "refresh": {
            "default": false,
            "description": "要求重新核验正文；有待处理的原工作页时仅尝试接回该页。",
            "title": "Refresh",
            "type": "boolean"
          },
          "transport": {
            "default": "auto",
            "description": "默认先读公开正文，仅结构缺失且已有绑定时补读；http禁用浏览器，opencli明确借用。验证、登录与付费墙不自动换身份重试。",
            "enum": [
              "auto",
              "http",
              "opencli"
            ],
            "title": "Transport",
            "type": "string"
          }
        },
        "title": "WechatReadOptions",
        "type": "object"
      },
      "XhsReadOptions": {
        "additionalProperties": false,
        "description": "小红书读取窗口；仅决定请求范围，不改变平台或模型配置。",
        "properties": {
          "comment_budget": {
            "default": 100,
            "description": "包含回复的总返回条数上限。",
            "minimum": 1,
            "title": "Comment Budget",
            "type": "integer"
          },
          "comment_limit": {
            "default": 10,
            "description": "请求的主评论窗口，非全站评论总量。",
            "minimum": 1,
            "title": "Comment Limit",
            "type": "integer"
          },
          "continue_comments": {
            "anyOf": [
              {
                "pattern": "^[a-f0-9]{64}$",
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "仅同任务、同笔记及排序：原样传回 comments_metadata.continuation.continue_comments。",
            "title": "Continue Comments"
          },
          "image_indexes": {
            "anyOf": [
              {
                "items": {
                  "minimum": 0,
                  "type": "integer"
                },
                "type": "array"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "OCR原始图片的零基索引；不填为全部内容图，不包含评论图。空列表表示本次不选图。",
            "title": "Image Indexes"
          },
          "max_images": {
            "anyOf": [
              {
                "minimum": 1,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "本次下载/识别图片的显式执行上限；超过时保留未执行缺口，不缩小请求分母。",
            "title": "Max Images"
          },
          "refresh_collection": {
            "default": false,
            "description": "显式重新读取页面；默认在同一任务范围内复用一天内已采集快照，改选图/模型只补加工，不暗中刷新。复用会返回原采集时间。",
            "title": "Refresh Collection",
            "type": "boolean"
          }
        },
        "title": "XhsReadOptions",
        "type": "object"
      },
      "YouTubePosition": {
        "additionalProperties": false,
        "properties": {
          "next_root": {
            "anyOf": [
              {
                "maxLength": 4096,
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "title": "Next Root"
          },
          "order": {
            "enum": [
              "relevance",
              "time"
            ],
            "title": "Order",
            "type": "string"
          },
          "pending": {
            "items": {
              "$ref": "#/$defs/YouTubeReplyPosition"
            },
            "title": "Pending",
            "type": "array"
          },
          "seen_ids": {
            "items": {
              "type": "string"
            },
            "title": "Seen Ids",
            "type": "array"
          },
          "video_id": {
            "maxLength": 64,
            "minLength": 1,
            "title": "Video Id",
            "type": "string"
          }
        },
        "required": [
          "video_id",
          "order",
          "next_root",
          "pending"
        ],
        "title": "YouTubePosition",
        "type": "object"
      },
      "YouTubeReplyPosition": {
        "additionalProperties": false,
        "properties": {
          "read": {
            "minimum": 0,
            "title": "Read",
            "type": "integer"
          },
          "root": {
            "maxLength": 256,
            "minLength": 1,
            "title": "Root",
            "type": "string"
          },
          "token": {
            "default": "",
            "maxLength": 4096,
            "title": "Token",
            "type": "string"
          },
          "total": {
            "minimum": 1,
            "title": "Total",
            "type": "integer"
          }
        },
        "required": [
          "root",
          "total",
          "read"
        ],
        "title": "YouTubeReplyPosition",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "academic_reference": {
        "default": "",
        "description": "search_academic返回的fulltext_ref.version_id。提供时按固定文献卡提交独立学术全文任务，url须与该卡片一致；用get_task_status和read_knowledge读取结果。",
        "pattern": "^(?:[a-f0-9]{64})?$",
        "title": "Academic Reference",
        "type": "string"
      },
      "academic_refresh": {
        "default": false,
        "description": "学术全文显式要求重新核验来源；默认允许复用一天内同文献卡、同处理版本的固定证据，并说明未重新联网核验。",
        "title": "Academic Refresh",
        "type": "boolean"
      },
      "auto_multimodal": {
        "default": false,
        "description": "为 true 时允许图片 OCR、视频或音频转写、视觉理解等多媒体处理；可能较慢，可能产生后台任务，完成后可按返回字段等待并重读详情。",
        "title": "Auto Multimodal",
        "type": "boolean"
      },
      "comments": {
        "anyOf": [
          {
            "$ref": "#/$defs/CommentReadOptions"
          },
          {
            "type": "null"
          }
        ],
        "default": null
      },
      "deadline_s": {
        "default": 600,
        "description": "增强任务有效执行预算秒数；排队和用户等待单独计时。到期任务停止接收结果，原生计算返回前仍保留资源租约，不自动延长或重试。",
        "maximum": 3600,
        "minimum": 1,
        "title": "Deadline S",
        "type": "number"
      },
      "document": {
        "anyOf": [
          {
            "$ref": "#/$defs/DocumentReadOptions"
          },
          {
            "type": "null"
          }
        ],
        "default": null
      },
      "enable_comment_filtering": {
        "default": false,
        "description": "为 true 时允许评论筛选或评论分析；可能增加耗时，失败时应保留原始评论或退化说明。",
        "title": "Enable Comment Filtering",
        "type": "boolean"
      },
      "enable_deep_analysis": {
        "default": false,
        "description": "为 true 时允许更深的图片、视频、音频或内容分析；成本更高，可能较慢或产生后台任务。",
        "title": "Enable Deep Analysis",
        "type": "boolean"
      },
      "github": {
        "anyOf": [
          {
            "$ref": "#/$defs/GitHubReadOptions"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "GitHub对象范围；普通URL可不填。主页默认目录概览，kind=readme读说明，file/tree配path；非默认分支URL用ref消歧。评论默认每流一页，按next_page续读。异步任务沿固定commit和已完成页恢复。"
      },
      "include_comments": {
        "anyOf": [
          {
            "type": "boolean"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "明确允许或禁止评论采集；未指定时跟随评论分析开关。",
        "title": "Include Comments"
      },
      "include_ocr": {
        "anyOf": [
          {
            "type": "boolean"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "明确允许或禁止图片OCR；未指定时跟随多模态开关。",
        "title": "Include Ocr"
      },
      "include_transcript": {
        "anyOf": [
          {
            "type": "boolean"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "明确允许或禁止字幕/ASR；未指定时跟随增强开关。允许时由有界持久任务执行。",
        "title": "Include Transcript"
      },
      "language": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "本次字幕/ASR语言，ISO639如zh/en或auto；不修改进程默认语言。",
        "title": "Language"
      },
      "media": {
        "anyOf": [
          {
            "$ref": "#/$defs/MediaReadOptions"
          },
          {
            "type": "null"
          }
        ],
        "default": null
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_session_id": {
        "default": "",
        "description": "旧研究会话别名。普通调用留空；保留兼容。",
        "title": "Research Session Id",
        "type": "string"
      },
      "research_task_id": {
        "default": "",
        "description": "可选的 kr_research 任务 ID；提供后返回 research_receipt。",
        "title": "Research Task Id",
        "type": "string"
      },
      "task_limits": {
        "anyOf": [
          {
            "$ref": "#/$defs/TaskLimitOptions"
          },
          {
            "type": "null"
          }
        ],
        "default": null
      },
      "task_scope_id": {
        "default": "",
        "description": "任务范围 ID。普通调用留空；用于等待或聚合同一任务范围的后台任务。",
        "title": "Task Scope Id",
        "type": "string"
      },
      "url": {
        "description": "内容 URL。支持开放网页和已实现的平台详情 URL；返回正文、元数据、评论、字幕或转写线索、图片或视频处理结果、证据字段、错误和后台任务引用。",
        "format": "uri",
        "title": "Url",
        "type": "string"
      },
      "wechat": {
        "anyOf": [
          {
            "$ref": "#/$defs/WechatReadOptions"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "微信读取窗口：默认先HTTP，仅正文结构缺失且已绑定时用浏览器补读；http禁用浏览器，opencli明确借用，不绕过验证。image_indexes为零基图片范围，include_attachments取公开PDF；增强在持久任务中执行。"
      },
      "work_scope_id": {
        "default": "",
        "description": "工作范围 ID。普通调用留空；用于把后台任务绑定到同一工作范围。",
        "title": "Work Scope Id",
        "type": "string"
      },
      "xhs": {
        "anyOf": [
          {
            "$ref": "#/$defs/XhsReadOptions"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "小红书请求窗口：OCR默认全部内容图片，image_indexes可选原始零基索引；执行上限导致未完成时返回缺口。评论按根窗口和总条数预算读取。只要正文请显式关闭OCR和转写，不下载媒体。"
      },
      "youtube_browser_fallback": {
        "default": true,
        "description": "请求 YouTube 字幕失败时默认借用日常 Chrome 读取一次文字记录；429保留并提示切换节点。false关闭备用，不自动登录、换代理或后台轮询。",
        "title": "Youtube Browser Fallback",
        "type": "boolean"
      }
    },
    "required": [
      "url"
    ],
    "title": "get_content_detailArguments",
    "type": "object"
  },
  "output": {
    "$defs": {
      "EvidenceReference": {
        "additionalProperties": true,
        "properties": {
          "captured_at": {
            "anyOf": [
              {
                "type": "number"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Captured At"
          },
          "kind": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Kind"
          },
          "source_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Source Id"
          },
          "version_id": {
            "minLength": 1,
            "title": "Version Id",
            "type": "string"
          }
        },
        "required": [
          "version_id"
        ],
        "title": "EvidenceReference",
        "type": "object"
      }
    },
    "additionalProperties": true,
    "properties": {
      "accepted": {
        "anyOf": [
          {
            "type": "boolean"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Accepted"
      },
      "comment_gaps": {
        "anyOf": [
          {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Comment Gaps"
      },
      "comments": {
        "anyOf": [
          {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Comments"
      },
      "content": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Content"
      },
      "content_coverage": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Content Coverage"
      },
      "error": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Error"
      },
      "evidence_assets": {
        "anyOf": [
          {
            "items": {
              "$ref": "#/$defs/EvidenceReference"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Evidence Assets"
      },
      "result": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Result"
      },
      "status": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Status"
      },
      "task_id": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Task Id"
      }
    },
    "title": "DetailResult",
    "type": "object"
  }
}
```

## get_task_status

查询后台理解任务状态。

不传 task_id 时返回最近任务列表；传入 task_id 时返回单个任务详情。
只读；可等待绑定范围内的阻塞任务进入终态。
wait=true 可能阻塞到 max_wait_s。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchReadPayload": {
        "additionalProperties": false,
        "properties": {
          "cursor": {
            "default": "",
            "title": "Cursor",
            "type": "string"
          },
          "history": {
            "default": false,
            "title": "History",
            "type": "boolean"
          },
          "limit": {
            "default": 20,
            "maximum": 100,
            "minimum": 1,
            "title": "Limit",
            "type": "integer"
          },
          "max_chars": {
            "default": 8000,
            "maximum": 24000,
            "minimum": 2000,
            "title": "Max Chars",
            "type": "integer"
          },
          "project_id": {
            "default": "",
            "title": "Project Id",
            "type": "string"
          },
          "query": {
            "default": "",
            "maxLength": 500,
            "title": "Query",
            "type": "string"
          },
          "start": {
            "default": 0,
            "minimum": 0,
            "title": "Start",
            "type": "integer"
          },
          "task_id": {
            "default": "",
            "title": "Task Id",
            "type": "string"
          },
          "version_id": {
            "default": "",
            "title": "Version Id",
            "type": "string"
          }
        },
        "title": "ResearchReadPayload",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "compact": {
        "default": false,
        "description": "为 true 时返回聚合摘要，不返回完整最近任务列表。",
        "title": "Compact",
        "type": "boolean"
      },
      "content_id": {
        "default": "",
        "description": "平台内容 ID。可用于等待绑定到该内容的后台任务。",
        "title": "Content Id",
        "type": "string"
      },
      "limit": {
        "default": 20,
        "description": "返回最近任务数量。",
        "maximum": 100,
        "minimum": 1,
        "title": "Limit",
        "type": "integer"
      },
      "max_wait_s": {
        "default": 0.0,
        "description": "wait=true 时最长等待秒数；0 表示使用运行时默认值。",
        "maximum": 600,
        "minimum": 0,
        "title": "Max Wait S",
        "type": "number"
      },
      "receipt_request_id": {
        "default": "",
        "description": "只读查询公共执行回执；recent列出最近动作，否则传原request_id。",
        "maxLength": 128,
        "title": "Receipt Request Id",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_action": {
        "default": "",
        "description": "可选只读查询：list/inspect/files读取kr_research同一账本的任务、详情或产物；evidence_search/evidence_fetch读取已保存固定证据。空值沿用后台任务查询，不负责启动或完成研究。",
        "enum": [
          "",
          "list",
          "inspect",
          "files",
          "evidence_search",
          "evidence_fetch"
        ],
        "title": "Research Action",
        "type": "string"
      },
      "research_payload": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchReadPayload"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "只读查询参数：query/limit或version_id/start/max_chars；inspect/files使用task_id。"
      },
      "research_session_id": {
        "default": "",
        "description": "旧研究会话别名。普通调用留空；保留兼容。",
        "title": "Research Session Id",
        "type": "string"
      },
      "source_url": {
        "default": "",
        "description": "源内容 URL。可用于等待绑定到该来源的后台任务。",
        "title": "Source Url",
        "type": "string"
      },
      "task_id": {
        "default": "",
        "description": "任务 ID。仅查询；取消或恢复用 control_task。summary/compact返回摘要。",
        "title": "Task Id",
        "type": "string"
      },
      "task_scope_id": {
        "default": "",
        "description": "任务作用域 ID。由上游详情调用返回；普通调用留空。",
        "title": "Task Scope Id",
        "type": "string"
      },
      "wait": {
        "default": false,
        "description": "为 true 时等待指定 task/scope/source 的阻塞任务进入终态；可能变慢。",
        "title": "Wait",
        "type": "boolean"
      },
      "work_scope_id": {
        "default": "",
        "description": "工作作用域 ID。由上游详情调用返回；普通调用留空。",
        "title": "Work Scope Id",
        "type": "string"
      }
    },
    "title": "get_task_statusArguments",
    "type": "object"
  },
  "output": {
    "$defs": {
      "EvidenceReference": {
        "additionalProperties": true,
        "properties": {
          "captured_at": {
            "anyOf": [
              {
                "type": "number"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Captured At"
          },
          "kind": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Kind"
          },
          "source_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Source Id"
          },
          "version_id": {
            "minLength": 1,
            "title": "Version Id",
            "type": "string"
          }
        },
        "required": [
          "version_id"
        ],
        "title": "EvidenceReference",
        "type": "object"
      }
    },
    "additionalProperties": true,
    "properties": {
      "accepted": {
        "anyOf": [
          {
            "type": "boolean"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Accepted"
      },
      "content_coverage": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Content Coverage"
      },
      "error": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Error"
      },
      "evidence_assets": {
        "anyOf": [
          {
            "items": {
              "$ref": "#/$defs/EvidenceReference"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Evidence Assets"
      },
      "pending": {
        "anyOf": [
          {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Pending"
      },
      "result": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Result"
      },
      "status": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Status"
      },
      "task": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Task"
      },
      "task_id": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Task Id"
      },
      "tasks": {
        "anyOf": [
          {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Tasks"
      },
      "terminal": {
        "anyOf": [
          {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Terminal"
      }
    },
    "title": "TaskStatusResult",
    "type": "object"
  }
}
```

## health_check

检查 KnowledgeRadar 的关键平台和运行依赖状态。

返回整体状态、平台探活、登录态、浏览器会话、任务队列、provider 和降级摘要。
full 可能较慢；summary/light/lite 返回轻量摘要。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "additionalProperties": false,
    "properties": {
      "mode": {
        "default": "summary",
        "description": "runtime：内核外只读状态，不启动、不探平台，可有界等待恢复；默认summary为只读声明/任务摘要；诊断用diagnostic_summary，完整探活用full。未知浏览器执行只查原回执：reconcile_browser_operation:<platform>；显式接受确定结果或放弃原操作：resolve_browser_operation:<platform>:<accept_result|abandon>:<原operation_id>，均不重放；仅支持zhihu/boss/liepin/maimai。微信读书认证检查probe_browser_auth:weread，显式登录交接request_browser_interaction:weread:login，结束自有登录页release_browser_interaction:weread。",
        "title": "Mode",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "wait_seconds": {
        "default": 0,
        "description": "仅mode=runtime：有界等待现有恢复，最长30秒；不启动内核、不重试业务。",
        "maximum": 30,
        "minimum": 0,
        "title": "Wait Seconds",
        "type": "number"
      }
    },
    "title": "health_checkArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## kr_research

高层研究感知入口。

按需建立持久研究任务；不是官方搜索的前置许可。返回 KR 能力握手、
来源生态路线和可选第一波低风险证据；不会自动启动登录态浏览器、
不绕过验证码/付费墙，也不会把路线固定成强制工具序列。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchQuery": {
        "additionalProperties": false,
        "description": "执行者查询族；枚举和约束直接投影到MCP/CLI同源合同。",
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "family_id": {
            "default": "",
            "title": "Family Id",
            "type": "string"
          },
          "gap_id": {
            "default": "",
            "title": "Gap Id",
            "type": "string"
          },
          "intent": {
            "enum": [
              "discovery",
              "counterevidence",
              "implementation",
              "experience",
              "citation_follow",
              "gap_follow",
              "pagination"
            ],
            "title": "Intent",
            "type": "string"
          },
          "language": {
            "default": "unknown",
            "maxLength": 24,
            "title": "Language",
            "type": "string"
          },
          "parent_event_id": {
            "default": "",
            "title": "Parent Event Id",
            "type": "string"
          },
          "query": {
            "maxLength": 500,
            "minLength": 1,
            "pattern": "\\S",
            "title": "Query",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "source_ecology": {
            "default": "*",
            "title": "Source Ecology",
            "type": "string"
          }
        },
        "required": [
          "query",
          "intent"
        ],
        "title": "ResearchQuery",
        "type": "object"
      },
      "ResearchQuestion": {
        "additionalProperties": false,
        "description": "Agent-declared scope; absence never means universal coverage.",
        "properties": {
          "content_scope": {
            "default": "",
            "maxLength": 500,
            "title": "Content Scope",
            "type": "string"
          },
          "information_roles": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Information Roles",
            "type": "array"
          },
          "languages": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Languages",
            "type": "array"
          },
          "populations": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Populations",
            "type": "array"
          },
          "question_id": {
            "maxLength": 128,
            "minLength": 1,
            "pattern": "\\S",
            "title": "Question Id",
            "type": "string"
          },
          "regions": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Regions",
            "type": "array"
          },
          "required": {
            "default": true,
            "title": "Required",
            "type": "boolean"
          },
          "text": {
            "maxLength": 2000,
            "minLength": 1,
            "pattern": "\\S",
            "title": "Text",
            "type": "string"
          },
          "time_scope": {
            "default": "",
            "maxLength": 500,
            "title": "Time Scope",
            "type": "string"
          }
        },
        "required": [
          "question_id",
          "text"
        ],
        "title": "ResearchQuestion",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "archive_local_only": {
        "default": false,
        "description": "用户明确要求本项研究仅留本机时设置，任务级限制跨回合保留。",
        "title": "Archive Local Only",
        "type": "boolean"
      },
      "budget": {
        "default": "balanced",
        "description": "预算档位；控制建议深度和首轮数量，不固定工具序列。",
        "enum": [
          "fast",
          "balanced",
          "deep",
          "diagnostic"
        ],
        "title": "Budget",
        "type": "string"
      },
      "display_title": {
        "default": "",
        "description": "Codex 根据用户目标提供的简短中文任务名，建议12至24字，保留必要产品名；不放工具名、任务ID或执行限制。省略时从原始目标提取。",
        "maxLength": 80,
        "title": "Display Title",
        "type": "string"
      },
      "evidence_needs": {
        "default": "",
        "description": "可选证据需求，例如官方来源、学术、平台讨论、实现证据、近期性。",
        "title": "Evidence Needs",
        "type": "string"
      },
      "limit": {
        "default": 5,
        "description": "first_wave 每个低风险来源返回候选数量。",
        "maximum": 10,
        "minimum": 1,
        "title": "Limit",
        "type": "integer"
      },
      "mode": {
        "default": "plan_only",
        "description": "plan_only 只规划；first_wave 提交可取消的低风险后台搜索，返回任务句柄；deep_route 返回深度路线但不自动执行高风险详情。",
        "enum": [
          "plan_only",
          "first_wave",
          "deep_route"
        ],
        "title": "Mode",
        "type": "string"
      },
      "project_id": {
        "default": "",
        "description": "Codex明确选择的稳定项目ID，与显示名分离；不得按KR安装目录猜测。",
        "maxLength": 200,
        "title": "Project Id",
        "type": "string"
      },
      "project_name": {
        "default": "",
        "description": "可选项目名称，用于研究历史按项目归类；不提供时归入未分类项目。",
        "maxLength": 80,
        "title": "Project Name",
        "type": "string"
      },
      "queries": {
        "anyOf": [
          {
            "items": {
              "$ref": "#/$defs/ResearchQuery"
            },
            "minItems": 1,
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "执行者给出的类型化查询族；intent使用公开枚举。默认仅原语种草案，不伪造翻译。",
        "title": "Queries"
      },
      "questions": {
        "anyOf": [
          {
            "items": {
              "$ref": "#/$defs/ResearchQuestion"
            },
            "minItems": 1,
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "Codex显式选择的必要问题与范围；可在搜索后补充，不提供时保留既有范围或标记未知。",
        "title": "Questions"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_task_id": {
        "default": "",
        "description": "可选研究任务 ID。用于持久记录本次路线与后续完成状态；不是 host call-id 或 trace_context。",
        "title": "Research Task Id",
        "type": "string"
      },
      "source_ecology_hints": {
        "default": "",
        "description": "可选来源生态提示，逗号分隔，如 academic_literature_ecology,github_repository_ecology。",
        "title": "Source Ecology Hints",
        "type": "string"
      },
      "task": {
        "description": "研究/查证/感知任务目标。返回路线、来源生态和可选第一波证据。",
        "title": "Task",
        "type": "string"
      }
    },
    "required": [
      "task"
    ],
    "title": "kr_researchArguments",
    "type": "object"
  },
  "output": {
    "$defs": {
      "EvidenceReference": {
        "additionalProperties": true,
        "properties": {
          "captured_at": {
            "anyOf": [
              {
                "type": "number"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Captured At"
          },
          "kind": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Kind"
          },
          "source_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Source Id"
          },
          "version_id": {
            "minLength": 1,
            "title": "Version Id",
            "type": "string"
          }
        },
        "required": [
          "version_id"
        ],
        "title": "EvidenceReference",
        "type": "object"
      }
    },
    "additionalProperties": true,
    "properties": {
      "accepted": {
        "anyOf": [
          {
            "type": "boolean"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Accepted"
      },
      "content_coverage": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Content Coverage"
      },
      "error": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Error"
      },
      "evidence_assets": {
        "anyOf": [
          {
            "items": {
              "$ref": "#/$defs/EvidenceReference"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Evidence Assets"
      },
      "research_task_id": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Research Task Id"
      },
      "result": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Result"
      },
      "selected_source_ecologies": {
        "anyOf": [
          {
            "items": {
              "type": "string"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Selected Source Ecologies"
      },
      "status": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Status"
      },
      "task_id": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Task Id"
      }
    },
    "title": "ResearchWorkflowResult",
    "type": "object"
  }
}
```

## kr_web_search

开放 Web 搜索。

返回普通网页、新闻、博客、技术文档、论文页面、项目主页等候选 URL 和摘要。
不返回封闭平台登录内容。include_raw_content 可能增加耗时和响应体积。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "candidates_only": {
        "default": false,
        "description": "仅保留小红书笔记、招聘岗位或脉脉讨论链接。须指定对应 include_domains。",
        "title": "Candidates Only",
        "type": "boolean"
      },
      "complementary_providers": {
        "default": [],
        "description": "Agent明确选择的互补来源，最多六个已配置来源或实例；为空时按缺口顺序补查，不全源扇出。",
        "items": {
          "type": "string"
        },
        "title": "Complementary Providers",
        "type": "array"
      },
      "exclude_domains": {
        "default": [],
        "description": "排除的域名。",
        "items": {
          "type": "string"
        },
        "title": "Exclude Domains",
        "type": "array"
      },
      "freshness": {
        "default": "",
        "description": "时间过滤范围。空字符串表示不限制时间。",
        "enum": [
          "",
          "day",
          "week",
          "month",
          "year"
        ],
        "title": "Freshness",
        "type": "string"
      },
      "include_domains": {
        "default": [],
        "description": "允许的域名；返回结果强制后过滤，不承诺上游召回完整。",
        "items": {
          "type": "string"
        },
        "title": "Include Domains",
        "type": "array"
      },
      "include_raw_content": {
        "default": false,
        "description": "是否请求后端返回原始正文。可能增加响应体积和耗时。",
        "title": "Include Raw Content",
        "type": "boolean"
      },
      "language": {
        "default": "",
        "description": "搜索语言提示；支持情况随回执返回。",
        "title": "Language",
        "type": "string"
      },
      "limit": {
        "default": 5,
        "description": "候选目标数；单个服务可能只提供一批。",
        "minimum": 1,
        "title": "Limit",
        "type": "integer"
      },
      "provider": {
        "default": "auto",
        "description": "搜索后端。auto 在已配置且允许时优先 AnySearch，否则先试 DDGS；可在配置中心调整优先级，按缺口使用已授权补源；DDGS 无需独立服务；codex_web_search/codex_builtin_web_search 仅在对应 host capability card 有已验证调用契约时可用；youtube/yt/github/gh 为兼容旧调用的别名。",
        "enum": [
          "auto",
          "anysearch",
          "tavily",
          "brave",
          "exa",
          "ddgs",
          "codex_web_search",
          "codex_builtin_web_search",
          "youtube",
          "yt",
          "github",
          "gh"
        ],
        "title": "Provider",
        "type": "string"
      },
      "query": {
        "description": "开放 Web 搜索查询词。返回候选网页、新闻、博客、文档、项目主页等 URL 和摘要。",
        "title": "Query",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "require_constraints": {
        "default": false,
        "description": "为真时，不支持严格约束的来源在发送前跳过。",
        "title": "Require Constraints",
        "type": "boolean"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "description": "可选的 kr_research 任务 ID；提供后返回可供账本绑定的 research_receipt。",
        "title": "Research Task Id",
        "type": "string"
      },
      "timeout_s": {
        "default": 30,
        "description": "整个查询作业的期限秒数。",
        "maximum": 120,
        "minimum": 1,
        "title": "Timeout S",
        "type": "number"
      }
    },
    "required": [
      "query"
    ],
    "title": "kr_web_searchArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## manage_research_artifacts

用 list_targets 和宿主稳定 project_id 只读检查项目默认归档目标；不授予权限、不列出其他项目。授权目标、交付固定报告及全部有效来源正文。新任务按动态项目/年/月/日/时间任务归档，最终报告命名总报告.md；未引用和反证同样保留，报告与来源完成分别回读。晚绑定补交历史固定版本；旧布局用plan_archive_layout检查归属/身份/哈希，再以同plan_id调用apply_archive_layout。历史固定证据用plan_evidence_import/apply_evidence_import保留原ID接入；已有报告用plan_adopt_archive/apply_adopt_archive核对后原地登记。选取只生成链接并复用正文；人改、移动或删除受保护，命名不调用模型。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "AdoptArchive": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "enum": [
              "plan_adopt_archive",
              "apply_adopt_archive"
            ],
            "title": "Action",
            "type": "string"
          },
          "existing_sources": {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "maxItems": 100,
            "title": "Existing Sources",
            "type": "array"
          },
          "plan_id": {
            "default": "",
            "pattern": "^(?:[a-f0-9]{64})?$",
            "title": "Plan Id",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "relative_path": {
            "maxLength": 1024,
            "minLength": 1,
            "title": "Relative Path",
            "type": "string"
          },
          "report_name": {
            "default": "总报告.md",
            "title": "Report Name",
            "type": "string"
          },
          "report_version_id": {
            "pattern": "^[a-f0-9]{64}$",
            "title": "Report Version Id",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "action",
          "project_id",
          "task_id",
          "relative_path",
          "report_version_id"
        ],
        "title": "AdoptArchive",
        "type": "object"
      },
      "ApplyArchiveLayout": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "apply_archive_layout",
            "title": "Action",
            "type": "string"
          },
          "plan_id": {
            "maxLength": 64,
            "minLength": 64,
            "title": "Plan Id",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "target_layout": {
            "default": "project-calendar-task-v3",
            "enum": [
              "project-calendar-task-v3",
              "project-year-task-v2"
            ],
            "title": "Target Layout",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "action",
          "task_id",
          "project_id",
          "plan_id"
        ],
        "title": "ApplyArchiveLayout",
        "type": "object"
      },
      "ArchiveAudit": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "archive_audit",
            "title": "Action",
            "type": "string"
          },
          "cursor": {
            "default": "",
            "maxLength": 110,
            "pattern": "^[A-Za-z0-9_.-]*$",
            "title": "Cursor",
            "type": "string"
          },
          "limit": {
            "default": 50,
            "maximum": 100,
            "minimum": 1,
            "title": "Limit",
            "type": "integer"
          }
        },
        "required": [
          "action"
        ],
        "title": "ArchiveAudit",
        "type": "object"
      },
      "ArchiveStatus": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "archive_status",
            "title": "Action",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "action",
          "task_id"
        ],
        "title": "ArchiveStatus",
        "type": "object"
      },
      "ArchiveTask": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "archive_task",
            "title": "Action",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "action",
          "task_id"
        ],
        "title": "ArchiveTask",
        "type": "object"
      },
      "AttachEvidence": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "attach_evidence",
            "title": "Action",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Task Id",
            "type": "string"
          },
          "version_ids": {
            "items": {
              "type": "string"
            },
            "maxItems": 100,
            "minItems": 1,
            "title": "Version Ids",
            "type": "array"
          }
        },
        "required": [
          "action",
          "project_id",
          "task_id",
          "version_ids"
        ],
        "title": "AttachEvidence",
        "type": "object"
      },
      "Authorize": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "authorize_destination",
            "title": "Action",
            "type": "string"
          },
          "approved_root": {
            "title": "Approved Root",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          }
        },
        "required": [
          "action",
          "approved_root",
          "project_id"
        ],
        "title": "Authorize",
        "type": "object"
      },
      "BindContext": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "bind_context",
            "title": "Action",
            "type": "string"
          },
          "adopt_legacy_scopes": {
            "default": false,
            "title": "Adopt Legacy Scopes",
            "type": "boolean"
          },
          "allow_shared_local_root": {
            "default": false,
            "description": "仅当不同真实项目明确共用已授权本地根时设置；调研主题/新对话不能据此新建项目。",
            "title": "Allow Shared Local Root",
            "type": "boolean"
          },
          "local_grant_id": {
            "title": "Local Grant Id",
            "type": "string"
          },
          "local_report_path": {
            "title": "Local Report Path",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "project_name": {
            "maxLength": 80,
            "minLength": 1,
            "title": "Project Name",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Task Id",
            "type": "string"
          },
          "task_title": {
            "maxLength": 80,
            "minLength": 1,
            "title": "Task Title",
            "type": "string"
          },
          "vault_grant_id": {
            "default": "",
            "title": "Vault Grant Id",
            "type": "string"
          },
          "vault_project_dir": {
            "default": "",
            "description": "Codex选择的Vault项目目录；同一项目跨任务复用。初次绑定遇已有目录时必须明确提供，不自动加序号新建项目。",
            "title": "Vault Project Dir",
            "type": "string"
          },
          "vault_required": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "省略时沿用本项目已有的Vault交付要求；true必须有Vault授权，false仅对新任务显式选择仅本地保存。",
            "title": "Vault Required"
          }
        },
        "required": [
          "action",
          "task_id",
          "project_id",
          "project_name",
          "task_title",
          "local_grant_id",
          "local_report_path"
        ],
        "title": "BindContext",
        "type": "object"
      },
      "CommentExcerpt": {
        "additionalProperties": false,
        "properties": {
          "by_creator": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "By Creator"
          },
          "comment_id": {
            "pattern": "^[A-Za-z0-9_-]{1,100}$",
            "title": "Comment Id",
            "type": "string"
          },
          "kind": {
            "const": "comment",
            "title": "Kind",
            "type": "string"
          },
          "parent_comment_id": {
            "anyOf": [
              {
                "pattern": "^[A-Za-z0-9_-]{1,100}$",
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Parent Comment Id"
          },
          "pinned": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Pinned"
          }
        },
        "required": [
          "kind",
          "comment_id"
        ],
        "title": "CommentExcerpt",
        "type": "object"
      },
      "ConfigureArchive": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "configure_research_archive",
            "title": "Action",
            "type": "string"
          },
          "enable_inbox": {
            "default": false,
            "title": "Enable Inbox",
            "type": "boolean"
          },
          "include_receipts": {
            "description": "仅补投预览中明确选定、未绑定的旧回执。默认只对新任务生效。",
            "items": {
              "type": "string"
            },
            "maxItems": 100,
            "title": "Include Receipts",
            "type": "array"
          },
          "local_grant_id": {
            "pattern": "^[a-f0-9]{32}$",
            "title": "Local Grant Id",
            "type": "string"
          },
          "preview": {
            "default": false,
            "title": "Preview",
            "type": "boolean"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "project_name": {
            "maxLength": 80,
            "minLength": 1,
            "title": "Project Name",
            "type": "string"
          },
          "vault_grant_id": {
            "default": "",
            "pattern": "^([a-f0-9]{32})?$",
            "title": "Vault Grant Id",
            "type": "string"
          },
          "vault_project_dir": {
            "default": "",
            "maxLength": 120,
            "title": "Vault Project Dir",
            "type": "string"
          }
        },
        "required": [
          "action",
          "project_id",
          "project_name",
          "local_grant_id"
        ],
        "title": "ConfigureArchive",
        "type": "object"
      },
      "Deliver": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "deliver",
            "title": "Action",
            "type": "string"
          },
          "grant_id": {
            "pattern": "^[a-f0-9]{32}$",
            "title": "Grant Id",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "project_name": {
            "default": "",
            "description": "可读项目名；省略时复用任务元数据，不用项目ID命名目录。",
            "maxLength": 80,
            "title": "Project Name",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Task Id",
            "type": "string"
          },
          "task_title": {
            "default": "",
            "description": "可读任务名；省略时复用任务元数据。",
            "maxLength": 80,
            "title": "Task Title",
            "type": "string"
          },
          "version_ids": {
            "items": {
              "type": "string"
            },
            "maxItems": 100,
            "minItems": 1,
            "title": "Version Ids",
            "type": "array"
          }
        },
        "required": [
          "action",
          "grant_id",
          "project_id",
          "task_id",
          "version_ids"
        ],
        "title": "Deliver",
        "type": "object"
      },
      "DeliveryStatus": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "delivery_status",
            "title": "Action",
            "type": "string"
          },
          "delivery_id": {
            "pattern": "^[a-f0-9]{64}$",
            "title": "Delivery Id",
            "type": "string"
          }
        },
        "required": [
          "action",
          "delivery_id"
        ],
        "title": "DeliveryStatus",
        "type": "object"
      },
      "ExistingNote": {
        "additionalProperties": false,
        "properties": {
          "name": {
            "maxLength": 255,
            "minLength": 4,
            "title": "Name",
            "type": "string"
          },
          "sha256": {
            "pattern": "^[a-f0-9]{64}$",
            "title": "Sha256",
            "type": "string"
          },
          "source_version_id": {
            "default": "",
            "pattern": "^(?:[a-f0-9]{64})?$",
            "title": "Source Version Id",
            "type": "string"
          }
        },
        "required": [
          "name",
          "sha256"
        ],
        "title": "ExistingNote",
        "type": "object"
      },
      "ImageExcerpt": {
        "additionalProperties": false,
        "properties": {
          "image_count": {
            "anyOf": [
              {
                "exclusiveMinimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Image Count"
          },
          "image_index": {
            "description": "原图顺序，从 0 开始。",
            "minimum": 0,
            "title": "Image Index",
            "type": "integer"
          },
          "kind": {
            "const": "image",
            "title": "Kind",
            "type": "string"
          }
        },
        "required": [
          "kind",
          "image_index"
        ],
        "title": "ImageExcerpt",
        "type": "object"
      },
      "ImportHistoricalEvidence": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "enum": [
              "plan_evidence_import",
              "apply_evidence_import"
            ],
            "title": "Action",
            "type": "string"
          },
          "approved_root": {
            "title": "Approved Root",
            "type": "string"
          },
          "plan_id": {
            "default": "",
            "pattern": "^(?:[a-f0-9]{64})?$",
            "title": "Plan Id",
            "type": "string"
          },
          "version_ids": {
            "items": {
              "type": "string"
            },
            "maxItems": 100,
            "minItems": 1,
            "title": "Version Ids",
            "type": "array"
          }
        },
        "required": [
          "action",
          "approved_root",
          "version_ids"
        ],
        "title": "ImportHistoricalEvidence",
        "type": "object"
      },
      "IntakeSource": {
        "additionalProperties": false,
        "description": "One exportable source as observed by the producer; intake never refetches it.",
        "properties": {
          "coverage": {
            "enum": [
              "link_only",
              "excerpt",
              "document_text"
            ],
            "title": "Coverage",
            "type": "string"
          },
          "reference": {
            "maxLength": 500,
            "minLength": 1,
            "title": "Reference",
            "type": "string"
          },
          "text": {
            "default": "",
            "maxLength": 2097152,
            "title": "Text",
            "type": "string"
          },
          "title": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Title",
            "type": "string"
          },
          "url": {
            "default": "",
            "maxLength": 2000,
            "title": "Url",
            "type": "string"
          }
        },
        "required": [
          "title",
          "reference",
          "coverage"
        ],
        "title": "IntakeSource",
        "type": "object"
      },
      "IntakeStatus": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "research_intake_status",
            "title": "Action",
            "type": "string"
          },
          "producer": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Producer",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "source_task_id": {
            "maxLength": 240,
            "minLength": 1,
            "title": "Source Task Id",
            "type": "string"
          },
          "version": {
            "default": "final",
            "maxLength": 48,
            "minLength": 1,
            "title": "Version",
            "type": "string"
          }
        },
        "required": [
          "action",
          "project_id",
          "producer",
          "source_task_id"
        ],
        "title": "IntakeStatus",
        "type": "object"
      },
      "ListTargets": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "list_targets",
            "title": "Action",
            "type": "string"
          },
          "project_id": {
            "default": "",
            "description": "宿主明确提供的稳定项目 ID。省略只返回提示，不列出其他项目。",
            "maxLength": 200,
            "title": "Project Id",
            "type": "string"
          }
        },
        "required": [
          "action"
        ],
        "title": "ListTargets",
        "type": "object"
      },
      "MediaExcerpt": {
        "additionalProperties": false,
        "description": "One observed fragment, not a claim that the entire work was read.",
        "properties": {
          "coverage": {
            "const": "excerpt",
            "title": "Coverage",
            "type": "string"
          },
          "media": {
            "anyOf": [
              {
                "$ref": "#/$defs/TimedExcerpt"
              },
              {
                "$ref": "#/$defs/ImageExcerpt"
              },
              {
                "$ref": "#/$defs/CommentExcerpt"
              }
            ],
            "title": "Media"
          },
          "reference": {
            "maxLength": 500,
            "minLength": 1,
            "title": "Reference",
            "type": "string"
          },
          "text": {
            "default": "",
            "maxLength": 2097152,
            "title": "Text",
            "type": "string"
          },
          "title": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Title",
            "type": "string"
          },
          "url": {
            "description": "作品原页，不传临时播放地址。",
            "maxLength": 2000,
            "minLength": 1,
            "title": "Url",
            "type": "string"
          }
        },
        "required": [
          "title",
          "reference",
          "url",
          "coverage",
          "media"
        ],
        "title": "MediaExcerpt",
        "type": "object"
      },
      "OrphanReportScan": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "scan_orphan_reports",
            "title": "Action",
            "type": "string"
          },
          "cursor": {
            "default": "",
            "maxLength": 12,
            "pattern": "^\\d*$",
            "title": "Cursor",
            "type": "string"
          },
          "limit": {
            "default": 100,
            "maximum": 500,
            "minimum": 1,
            "title": "Limit",
            "type": "integer"
          }
        },
        "required": [
          "action"
        ],
        "title": "OrphanReportScan",
        "type": "object"
      },
      "PlanArchiveLayout": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "plan_archive_layout",
            "title": "Action",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "target_layout": {
            "default": "project-calendar-task-v3",
            "enum": [
              "project-calendar-task-v3",
              "project-year-task-v2"
            ],
            "title": "Target Layout",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "action",
          "task_id",
          "project_id"
        ],
        "title": "PlanArchiveLayout",
        "type": "object"
      },
      "ProjectRecovery": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "enum": [
              "plan_project_recovery",
              "apply_project_recovery"
            ],
            "title": "Action",
            "type": "string"
          },
          "existing_notes": {
            "items": {
              "$ref": "#/$defs/ExistingNote"
            },
            "maxItems": 102,
            "title": "Existing Notes",
            "type": "array"
          },
          "local_grant_id": {
            "pattern": "^[a-f0-9]{32}$",
            "title": "Local Grant Id",
            "type": "string"
          },
          "plan_id": {
            "default": "",
            "pattern": "^(?:[a-f0-9]{64})?$",
            "title": "Plan Id",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "report_sha256": {
            "pattern": "^[a-f0-9]{64}$",
            "title": "Report Sha256",
            "type": "string"
          },
          "source_local_grant_id": {
            "pattern": "^[a-f0-9]{32}$",
            "title": "Source Local Grant Id",
            "type": "string"
          },
          "source_project_id": {
            "pattern": "^local-[a-f0-9]{32}$",
            "title": "Source Project Id",
            "type": "string"
          },
          "task_id": {
            "pattern": "^[a-zA-Z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          },
          "vault_grant_id": {
            "pattern": "^[a-f0-9]{32}$",
            "title": "Vault Grant Id",
            "type": "string"
          }
        },
        "required": [
          "action",
          "task_id",
          "source_project_id",
          "project_id",
          "source_local_grant_id",
          "local_grant_id",
          "vault_grant_id",
          "report_sha256"
        ],
        "title": "ProjectRecovery",
        "type": "object"
      },
      "RebindReportOutput": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "rebind_report_output",
            "title": "Action",
            "type": "string"
          },
          "local_report_path": {
            "default": "",
            "title": "Local Report Path",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Task Id",
            "type": "string"
          },
          "vault_report_path": {
            "default": "",
            "title": "Vault Report Path",
            "type": "string"
          }
        },
        "required": [
          "action",
          "task_id",
          "project_id"
        ],
        "title": "RebindReportOutput",
        "type": "object"
      },
      "ReceiveResearch": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "receive_research",
            "title": "Action",
            "type": "string"
          },
          "batch_ids": {
            "items": {
              "type": "string"
            },
            "maxItems": 1000,
            "title": "Batch Ids",
            "type": "array"
          },
          "content": {
            "default": "",
            "maxLength": 2097152,
            "title": "Content",
            "type": "string"
          },
          "local_only": {
            "default": false,
            "title": "Local Only",
            "type": "boolean"
          },
          "local_report_path": {
            "default": "",
            "maxLength": 1024,
            "title": "Local Report Path",
            "type": "string"
          },
          "occurred_at": {
            "description": "Original task time, ISO 8601 with timezone; never use import time.",
            "title": "Occurred At",
            "type": "string"
          },
          "previous_version": {
            "default": "",
            "maxLength": 48,
            "title": "Previous Version",
            "type": "string"
          },
          "producer": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Producer",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "research_task_id": {
            "default": "",
            "pattern": "^(?:[A-Za-z0-9_-]{1,96})?$",
            "title": "Research Task Id",
            "type": "string"
          },
          "result_state": {
            "default": "completed",
            "enum": [
              "awaiting_summary",
              "completed",
              "partial",
              "cancelled",
              "no_result"
            ],
            "title": "Result State",
            "type": "string"
          },
          "source_class": {
            "enum": [
              "kr_native",
              "codex_official",
              "external_plugin"
            ],
            "title": "Source Class",
            "type": "string"
          },
          "source_task_id": {
            "maxLength": 240,
            "minLength": 1,
            "title": "Source Task Id",
            "type": "string"
          },
          "sources": {
            "description": "Producer-observed sources, including uncited material. Link-only entries carry no document text.",
            "items": {
              "anyOf": [
                {
                  "$ref": "#/$defs/IntakeSource"
                },
                {
                  "$ref": "#/$defs/MediaExcerpt"
                }
              ]
            },
            "title": "Sources",
            "type": "array"
          },
          "title": {
            "maxLength": 80,
            "minLength": 1,
            "title": "Title",
            "type": "string"
          },
          "tools": {
            "items": {
              "type": "string"
            },
            "title": "Tools",
            "type": "array"
          },
          "version": {
            "default": "final",
            "maxLength": 48,
            "minLength": 1,
            "title": "Version",
            "type": "string"
          }
        },
        "required": [
          "action",
          "project_id",
          "producer",
          "source_task_id",
          "source_class",
          "title",
          "occurred_at"
        ],
        "title": "ReceiveResearch",
        "type": "object"
      },
      "RegisterReport": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "register_report",
            "title": "Action",
            "type": "string"
          },
          "approved_input_root": {
            "title": "Approved Input Root",
            "type": "string"
          },
          "defer_delivery": {
            "default": false,
            "description": "仅登记固定报告，交付仍待完成；已有文件原地登记前使用，不生成新的Vault副本。",
            "title": "Defer Delivery",
            "type": "boolean"
          },
          "derived_from": {
            "items": {
              "type": "string"
            },
            "maxItems": 100,
            "title": "Derived From",
            "type": "array"
          },
          "input_path": {
            "title": "Input Path",
            "type": "string"
          },
          "input_sha256": {
            "pattern": "^[a-f0-9]{64}$",
            "title": "Input Sha256",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "report_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Report Id",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Task Id",
            "type": "string"
          },
          "title": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Title",
            "type": "string"
          }
        },
        "required": [
          "action",
          "input_path",
          "approved_input_root",
          "input_sha256",
          "project_id",
          "task_id",
          "report_id",
          "title"
        ],
        "title": "RegisterReport",
        "type": "object"
      },
      "Reindex": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "upgrade_index",
            "title": "Action",
            "type": "string"
          }
        },
        "required": [
          "action"
        ],
        "title": "Reindex",
        "type": "object"
      },
      "RestoreResearch": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "restore_research",
            "title": "Action",
            "type": "string"
          },
          "approved_backup_root": {
            "title": "Approved Backup Root",
            "type": "string"
          },
          "approved_restore_root": {
            "title": "Approved Restore Root",
            "type": "string"
          },
          "restore_path": {
            "title": "Restore Path",
            "type": "string"
          },
          "snapshot_path": {
            "title": "Snapshot Path",
            "type": "string"
          }
        },
        "required": [
          "action",
          "approved_backup_root",
          "snapshot_path",
          "approved_restore_root",
          "restore_path"
        ],
        "title": "RestoreResearch",
        "type": "object"
      },
      "RetryArchive": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "retry_archive",
            "title": "Action",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "action",
          "task_id"
        ],
        "title": "RetryArchive",
        "type": "object"
      },
      "Revoke": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "revoke_destination",
            "title": "Action",
            "type": "string"
          },
          "grant_id": {
            "pattern": "^[a-f0-9]{32}$",
            "title": "Grant Id",
            "type": "string"
          }
        },
        "required": [
          "action",
          "grant_id"
        ],
        "title": "Revoke",
        "type": "object"
      },
      "SnapshotResearch": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "snapshot_research",
            "title": "Action",
            "type": "string"
          },
          "backup_grant_id": {
            "title": "Backup Grant Id",
            "type": "string"
          },
          "backup_name": {
            "title": "Backup Name",
            "type": "string"
          },
          "include_delivered_user_versions": {
            "default": false,
            "title": "Include Delivered User Versions",
            "type": "boolean"
          },
          "project_id": {
            "title": "Project Id",
            "type": "string"
          }
        },
        "required": [
          "action",
          "backup_grant_id",
          "project_id",
          "backup_name"
        ],
        "title": "SnapshotResearch",
        "type": "object"
      },
      "SourceBatch": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "stage_research_sources",
            "title": "Action",
            "type": "string"
          },
          "number": {
            "maximum": 1000,
            "minimum": 1,
            "title": "Number",
            "type": "integer"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "research_task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Research Task Id",
            "type": "string"
          },
          "sources": {
            "items": {
              "anyOf": [
                {
                  "$ref": "#/$defs/IntakeSource"
                },
                {
                  "$ref": "#/$defs/MediaExcerpt"
                }
              ]
            },
            "maxItems": 100,
            "minItems": 1,
            "title": "Sources",
            "type": "array"
          },
          "total": {
            "maximum": 1000,
            "minimum": 1,
            "title": "Total",
            "type": "integer"
          },
          "version": {
            "default": "final",
            "maxLength": 48,
            "minLength": 1,
            "title": "Version",
            "type": "string"
          }
        },
        "required": [
          "action",
          "project_id",
          "research_task_id",
          "number",
          "total",
          "sources"
        ],
        "title": "SourceBatch",
        "type": "object"
      },
      "SubmitReport": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "submit_report",
            "title": "Action",
            "type": "string"
          },
          "content": {
            "default": "",
            "maxLength": 2097152,
            "title": "Content",
            "type": "string"
          },
          "include_review": {
            "default": false,
            "title": "Include Review",
            "type": "boolean"
          },
          "input_path": {
            "default": "",
            "description": "已授权本地根内的UTF-8报告文件；按精确字节读取，不重排换行。",
            "title": "Input Path",
            "type": "string"
          },
          "input_sha256": {
            "default": "",
            "pattern": "^(?:[a-f0-9]{64})?$",
            "title": "Input Sha256",
            "type": "string"
          },
          "local_report_path": {
            "default": "",
            "title": "Local Report Path",
            "type": "string"
          },
          "project_id": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Project Id",
            "type": "string"
          },
          "replace_pending_report_version": {
            "default": "",
            "description": "显式替换未交付当前稿时，必须匹配当前固定版本；原稿及失败状态留历史，不覆盖文件。",
            "pattern": "^(?:[a-f0-9]{64})?$",
            "title": "Replace Pending Report Version",
            "type": "string"
          },
          "report_id": {
            "default": "final",
            "maxLength": 200,
            "minLength": 1,
            "title": "Report Id",
            "type": "string"
          },
          "report_role": {
            "default": "final",
            "enum": [
              "final",
              "stage"
            ],
            "title": "Report Role",
            "type": "string"
          },
          "source_round": {
            "default": "",
            "title": "Source Round",
            "type": "string"
          },
          "source_version_id": {
            "default": "",
            "description": "同项目同任务的已固定报告版本；不重新序列化。",
            "pattern": "^(?:[a-f0-9]{64})?$",
            "title": "Source Version Id",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "title": "Task Id",
            "type": "string"
          },
          "title": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Title",
            "type": "string"
          }
        },
        "required": [
          "action",
          "task_id",
          "project_id",
          "title"
        ],
        "title": "SubmitReport",
        "type": "object"
      },
      "TimedExcerpt": {
        "additionalProperties": false,
        "properties": {
          "end_s": {
            "minimum": 0,
            "title": "End S",
            "type": "number"
          },
          "kind": {
            "enum": [
              "speech",
              "subtitle",
              "frame"
            ],
            "title": "Kind",
            "type": "string"
          },
          "start_s": {
            "minimum": 0,
            "title": "Start S",
            "type": "number"
          }
        },
        "required": [
          "kind",
          "start_s",
          "end_s"
        ],
        "title": "TimedExcerpt",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "request": {
        "discriminator": {
          "mapping": {
            "apply_adopt_archive": "#/$defs/AdoptArchive",
            "apply_archive_layout": "#/$defs/ApplyArchiveLayout",
            "apply_evidence_import": "#/$defs/ImportHistoricalEvidence",
            "apply_project_recovery": "#/$defs/ProjectRecovery",
            "archive_audit": "#/$defs/ArchiveAudit",
            "archive_status": "#/$defs/ArchiveStatus",
            "archive_task": "#/$defs/ArchiveTask",
            "attach_evidence": "#/$defs/AttachEvidence",
            "authorize_destination": "#/$defs/Authorize",
            "bind_context": "#/$defs/BindContext",
            "configure_research_archive": "#/$defs/ConfigureArchive",
            "deliver": "#/$defs/Deliver",
            "delivery_status": "#/$defs/DeliveryStatus",
            "list_targets": "#/$defs/ListTargets",
            "plan_adopt_archive": "#/$defs/AdoptArchive",
            "plan_archive_layout": "#/$defs/PlanArchiveLayout",
            "plan_evidence_import": "#/$defs/ImportHistoricalEvidence",
            "plan_project_recovery": "#/$defs/ProjectRecovery",
            "rebind_report_output": "#/$defs/RebindReportOutput",
            "receive_research": "#/$defs/ReceiveResearch",
            "register_report": "#/$defs/RegisterReport",
            "research_intake_status": "#/$defs/IntakeStatus",
            "restore_research": "#/$defs/RestoreResearch",
            "retry_archive": "#/$defs/RetryArchive",
            "revoke_destination": "#/$defs/Revoke",
            "scan_orphan_reports": "#/$defs/OrphanReportScan",
            "snapshot_research": "#/$defs/SnapshotResearch",
            "stage_research_sources": "#/$defs/SourceBatch",
            "submit_report": "#/$defs/SubmitReport",
            "upgrade_index": "#/$defs/Reindex"
          },
          "propertyName": "action"
        },
        "oneOf": [
          {
            "$ref": "#/$defs/ProjectRecovery"
          },
          {
            "$ref": "#/$defs/ListTargets"
          },
          {
            "$ref": "#/$defs/ConfigureArchive"
          },
          {
            "$ref": "#/$defs/SourceBatch"
          },
          {
            "$ref": "#/$defs/ReceiveResearch"
          },
          {
            "$ref": "#/$defs/IntakeStatus"
          },
          {
            "$ref": "#/$defs/RegisterReport"
          },
          {
            "$ref": "#/$defs/AdoptArchive"
          },
          {
            "$ref": "#/$defs/ImportHistoricalEvidence"
          },
          {
            "$ref": "#/$defs/AttachEvidence"
          },
          {
            "$ref": "#/$defs/Authorize"
          },
          {
            "$ref": "#/$defs/Revoke"
          },
          {
            "$ref": "#/$defs/Deliver"
          },
          {
            "$ref": "#/$defs/DeliveryStatus"
          },
          {
            "$ref": "#/$defs/Reindex"
          },
          {
            "$ref": "#/$defs/BindContext"
          },
          {
            "$ref": "#/$defs/SubmitReport"
          },
          {
            "$ref": "#/$defs/ArchiveTask"
          },
          {
            "$ref": "#/$defs/ArchiveStatus"
          },
          {
            "$ref": "#/$defs/RetryArchive"
          },
          {
            "$ref": "#/$defs/RebindReportOutput"
          },
          {
            "$ref": "#/$defs/PlanArchiveLayout"
          },
          {
            "$ref": "#/$defs/ApplyArchiveLayout"
          },
          {
            "$ref": "#/$defs/OrphanReportScan"
          },
          {
            "$ref": "#/$defs/ArchiveAudit"
          },
          {
            "$ref": "#/$defs/SnapshotResearch"
          },
          {
            "$ref": "#/$defs/RestoreResearch"
          }
        ],
        "title": "Request"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      }
    },
    "required": [
      "request"
    ],
    "title": "manage_research_artifactsArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## manage_xiaohongshu_accounts

查看小红书连接状态，或协助用户登录已绑定的日常浏览器。

begin_claim 打开登录页；用户完成扫码后调用 confirm_claim 或 recover 确认。
仅使用当前单账号；安全验证需要用户处理，不自动重试。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "additionalProperties": false,
    "properties": {
      "action": {
        "description": "summary 查看连接；begin_claim 打开日常浏览器扫码；confirm_claim/recover 确认登录。",
        "title": "Action",
        "type": "string"
      },
      "display_label": {
        "default": "",
        "description": "兼容参数，不保存账号池名称。",
        "title": "Display Label",
        "type": "string"
      },
      "masked_hint": {
        "default": "",
        "description": "兼容参数，不保存账号信息。",
        "title": "Masked Hint",
        "type": "string"
      },
      "profile_id": {
        "default": "",
        "description": "兼容参数；只允许当前绑定的单一日常浏览器。",
        "title": "Profile Id",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      }
    },
    "required": [
      "action"
    ],
    "title": "manage_xiaohongshu_accountsArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## process_local_evidence

解析授权文件并保留固定版本；图片/扫描件上传云端 OCR，文字PDF本地解析。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "DocumentReadOptions": {
        "additionalProperties": false,
        "properties": {
          "include_ocr": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "false禁止云OCR；true也增强疑似缺正文页；未填只补空文字层。",
            "title": "Include Ocr"
          },
          "page_numbers": {
            "anyOf": [
              {
                "items": {
                  "type": "integer"
                },
                "type": "array"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "原件物理页号，从1开始；不填读全部预算内页面。",
            "title": "Page Numbers"
          },
          "storage_allowed": {
            "default": true,
            "description": "false禁止持久处理快照；本地读取仍需显式根目录授权。",
            "title": "Storage Allowed",
            "type": "boolean"
          }
        },
        "title": "DocumentReadOptions",
        "type": "object"
      },
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      },
      "TaskLimitOptions": {
        "additionalProperties": false,
        "properties": {
          "overall_timeout_s": {
            "default": 86400,
            "description": "本次任务绝对授权期限，包含全部阶段。",
            "exclusiveMinimum": 0,
            "maximum": 604800,
            "title": "Overall Timeout S",
            "type": "number"
          },
          "progress_timeout_s": {
            "anyOf": [
              {
                "maximum": 3600,
                "minimum": 1,
                "type": "number"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "显式允许真实完成块进展续期；心跳不续期，始终受overall约束。",
            "title": "Progress Timeout S"
          },
          "queue_timeout_s": {
            "default": 3600,
            "description": "排队期限，不消耗执行预算。",
            "exclusiveMinimum": 0,
            "maximum": 604800,
            "title": "Queue Timeout S",
            "type": "number"
          },
          "user_wait_timeout_s": {
            "default": 86400,
            "description": "用户交互等待期限；不自动处理验证码。",
            "exclusiveMinimum": 0,
            "maximum": 604800,
            "title": "User Wait Timeout S",
            "type": "number"
          }
        },
        "title": "TaskLimitOptions",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "approved_input_root": {
        "default": "",
        "description": "新建处理时必填：用户授权读取的本地目录，输入必须位于其内。",
        "title": "Approved Input Root",
        "type": "string"
      },
      "component": {
        "default": "auto",
        "description": "auto：文字 PDF 本地解析，Office 用 docling，扫描/图片上传硅基流动 PaddleOCR-VL 1.5（需 SILICONFLOW_API_KEY），音频用本地 sherpa-onnx ASR。云失败明确报错，不转本地 OCR。",
        "title": "Component",
        "type": "string"
      },
      "document": {
        "anyOf": [
          {
            "$ref": "#/$defs/DocumentReadOptions"
          },
          {
            "type": "null"
          }
        ],
        "default": null
      },
      "input_path": {
        "default": "",
        "description": "新建处理时必填：用户明确提供的本地文件路径；不扫描目录。",
        "title": "Input Path",
        "type": "string"
      },
      "input_sha256": {
        "default": "",
        "description": "新建处理时必填：输入文件 SHA-256，绑定本次解析身份。",
        "pattern": "^$|^[a-f0-9]{64}$",
        "title": "Input Sha256",
        "type": "string"
      },
      "language": {
        "default": "auto",
        "description": "语言代码或 auto。",
        "title": "Language",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "description": "所属 kr_research 任务；不创建新研究生命周期。",
        "title": "Research Task Id",
        "type": "string"
      },
      "task_id": {
        "default": "",
        "description": "已有后台任务 ID；提供时只读取该任务结果，不重复执行。",
        "title": "Task Id",
        "type": "string"
      },
      "task_limits": {
        "anyOf": [
          {
            "$ref": "#/$defs/TaskLimitOptions"
          },
          {
            "type": "null"
          }
        ],
        "default": null
      },
      "timeout_s": {
        "default": 600,
        "maximum": 3600,
        "minimum": 1,
        "title": "Timeout S",
        "type": "number"
      }
    },
    "title": "process_local_evidenceArguments",
    "type": "object"
  },
  "output": {
    "$defs": {
      "EvidenceReference": {
        "additionalProperties": true,
        "properties": {
          "captured_at": {
            "anyOf": [
              {
                "type": "number"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Captured At"
          },
          "kind": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Kind"
          },
          "source_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Source Id"
          },
          "version_id": {
            "minLength": 1,
            "title": "Version Id",
            "type": "string"
          }
        },
        "required": [
          "version_id"
        ],
        "title": "EvidenceReference",
        "type": "object"
      }
    },
    "additionalProperties": true,
    "properties": {
      "accepted": {
        "anyOf": [
          {
            "type": "boolean"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Accepted"
      },
      "comment_gaps": {
        "anyOf": [
          {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Comment Gaps"
      },
      "comments": {
        "anyOf": [
          {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Comments"
      },
      "content": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Content"
      },
      "content_coverage": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Content Coverage"
      },
      "error": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Error"
      },
      "evidence_assets": {
        "anyOf": [
          {
            "items": {
              "$ref": "#/$defs/EvidenceReference"
            },
            "type": "array"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Evidence Assets"
      },
      "result": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Result"
      },
      "status": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Status"
      },
      "task_id": {
        "anyOf": [
          {
            "type": "string"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Task Id"
      }
    },
    "title": "DetailResult",
    "type": "object"
  }
}
```

## read_knowledge

检索本机固定证据和报告。search 返回候选与省略次数。kr: 仅是引用，不是资源地址；用本工具的 request 回读，沿用项目、任务与 asset.version_id，优先照用 reading.readback.request。search/fetch 的 max_chars 可省略（默认8000，范围2000–24000）。inspect按版本分页列出标题、例外或字面命中，compare_to对照同源修订；fetch按字符连续读；cohort 核对明确给出的冻结 ID、去重、分类和未知项上下界，不推断总体。指定项目或任务可校验范围，不扫描私人目录。action=evaluation读取评测观察、候选、维护谱系、等待Agent队列和题卡样本片段；只读，不启动评测。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "Cohort": {
        "additionalProperties": false,
        "description": "Reconcile a bounded, explicitly frozen roster. Do not infer semantics from search rank.",
        "properties": {
          "action": {
            "const": "cohort",
            "title": "Action",
            "type": "string"
          },
          "duplicates": {
            "additionalProperties": {
              "type": "string"
            },
            "description": "重复 ID 到保留 ID 的对应；不能成链或循环。",
            "title": "Duplicates",
            "type": "object"
          },
          "ids": {
            "items": {
              "type": "string"
            },
            "maxItems": 20000,
            "minItems": 1,
            "title": "Ids",
            "type": "array"
          },
          "labels": {
            "additionalProperties": {
              "enum": [
                "yes",
                "no",
                "unreadable",
                "unreviewed",
                "ambiguous"
              ],
              "type": "string"
            },
            "title": "Labels",
            "type": "object"
          },
          "limit": {
            "default": 50,
            "maximum": 100,
            "minimum": 1,
            "title": "Limit",
            "type": "integer"
          },
          "offset": {
            "default": 0,
            "minimum": 0,
            "title": "Offset",
            "type": "integer"
          },
          "roster_sha256": {
            "default": "",
            "pattern": "^([a-f0-9]{64})?$",
            "title": "Roster Sha256",
            "type": "string"
          }
        },
        "required": [
          "action",
          "ids"
        ],
        "title": "Cohort",
        "type": "object"
      },
      "EvaluationRead": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "evaluation",
            "title": "Action",
            "type": "string"
          },
          "after": {
            "default": 0,
            "minimum": 0,
            "title": "After",
            "type": "integer"
          },
          "candidate_id": {
            "default": "",
            "maxLength": 128,
            "title": "Candidate Id",
            "type": "string"
          },
          "case_id": {
            "default": "",
            "maxLength": 128,
            "title": "Case Id",
            "type": "string"
          },
          "example_index": {
            "default": 0,
            "maximum": 99,
            "minimum": 0,
            "title": "Example Index",
            "type": "integer"
          },
          "limit": {
            "default": 20,
            "maximum": 100,
            "minimum": 1,
            "title": "Limit",
            "type": "integer"
          },
          "max_chars": {
            "default": 4000,
            "maximum": 8000,
            "minimum": 1,
            "title": "Max Chars",
            "type": "integer"
          },
          "role": {
            "default": "input_hash",
            "enum": [
              "input_hash",
              "bad_hash",
              "good_hash"
            ],
            "title": "Role",
            "type": "string"
          },
          "start": {
            "default": 0,
            "minimum": 0,
            "title": "Start",
            "type": "integer"
          },
          "view": {
            "default": "overview",
            "enum": [
              "overview",
              "cases",
              "changes",
              "feedback",
              "queue",
              "candidates",
              "members",
              "example"
            ],
            "title": "View",
            "type": "string"
          }
        },
        "required": [
          "action"
        ],
        "title": "EvaluationRead",
        "type": "object"
      },
      "Fetch": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "fetch",
            "title": "Action",
            "type": "string"
          },
          "line_end": {
            "anyOf": [
              {
                "minimum": 1,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "可选原文结束行，包含该行；须同时提供line_start。",
            "title": "Line End"
          },
          "line_start": {
            "anyOf": [
              {
                "minimum": 1,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "description": "可选原文起始行；与非零start互斥。GitHub固定源码可直接按行读取。",
            "title": "Line Start"
          },
          "max_chars": {
            "default": 8000,
            "description": "max_chars 可省略，默认 8000，范围 2000–24000。正文 Unicode 字符预算；不含信封和定位信息。locators最多100项，截断明确标记；next_start连续续读正文。",
            "maximum": 24000,
            "minimum": 2000,
            "title": "Max Chars",
            "type": "integer"
          },
          "project_id": {
            "default": "",
            "title": "Project Id",
            "type": "string"
          },
          "start": {
            "default": 0,
            "minimum": 0,
            "title": "Start",
            "type": "integer"
          },
          "task_id": {
            "default": "",
            "title": "Task Id",
            "type": "string"
          },
          "version_id": {
            "description": "使用 asset.version_id；kr: 引用仅作定位，不是资源地址。",
            "pattern": "^[a-f0-9]{64}$",
            "title": "Version Id",
            "type": "string"
          }
        },
        "required": [
          "version_id",
          "action"
        ],
        "title": "Fetch",
        "type": "object"
      },
      "Inspect": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "inspect",
            "title": "Action",
            "type": "string"
          },
          "compare_to": {
            "default": "",
            "pattern": "^([a-f0-9]{64})?$",
            "title": "Compare To",
            "type": "string"
          },
          "context": {
            "default": 80,
            "maximum": 160,
            "minimum": 0,
            "title": "Context",
            "type": "integer"
          },
          "limit": {
            "default": 20,
            "maximum": 50,
            "minimum": 1,
            "title": "Limit",
            "type": "integer"
          },
          "offset": {
            "default": 0,
            "minimum": 0,
            "title": "Offset",
            "type": "integer"
          },
          "project_id": {
            "default": "",
            "title": "Project Id",
            "type": "string"
          },
          "query": {
            "default": "",
            "description": "逐字查找，可连续翻页；空值返回标题和可能的例外条款。",
            "maxLength": 500,
            "title": "Query",
            "type": "string"
          },
          "task_id": {
            "default": "",
            "title": "Task Id",
            "type": "string"
          },
          "version_id": {
            "description": "使用 asset.version_id；kr: 引用仅作定位，不是资源地址。",
            "pattern": "^[a-f0-9]{64}$",
            "title": "Version Id",
            "type": "string"
          }
        },
        "required": [
          "version_id",
          "action"
        ],
        "title": "Inspect",
        "type": "object"
      },
      "ResearchRead": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "research",
            "title": "Action",
            "type": "string"
          },
          "after_seq": {
            "default": 0,
            "minimum": 0,
            "title": "After Seq",
            "type": "integer"
          },
          "before_seq": {
            "default": 0,
            "minimum": 0,
            "title": "Before Seq",
            "type": "integer"
          },
          "include_folded": {
            "default": true,
            "title": "Include Folded",
            "type": "boolean"
          },
          "limit": {
            "default": 20,
            "maximum": 100,
            "minimum": 1,
            "title": "Limit",
            "type": "integer"
          },
          "max_chars": {
            "default": 8000,
            "description": "max_chars 可省略，默认 8000，范围 2000–24000。",
            "maximum": 24000,
            "minimum": 2000,
            "title": "Max Chars",
            "type": "integer"
          },
          "query": {
            "default": "",
            "maxLength": 500,
            "title": "Query",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "pattern": "^[A-Za-z0-9_-]+$",
            "title": "Task Id",
            "type": "string"
          },
          "view": {
            "default": "candidates",
            "enum": [
              "candidates",
              "changes",
              "queries",
              "questions",
              "notebook",
              "links",
              "relations",
              "feedback",
              "duplicates",
              "host_batches",
              "scopes",
              "assessments",
              "decisions",
              "actions",
              "requirements",
              "attempts",
              "coverages",
              "explorations",
              "exploration_dispositions",
              "review",
              "withdrawal_scenarios",
              "claims",
              "purposes",
              "alternatives_reviews",
              "withdrawal_reviews",
              "report_reviews",
              "local_observations",
              "investigations"
            ],
            "title": "View",
            "type": "string"
          }
        },
        "required": [
          "action",
          "task_id"
        ],
        "title": "ResearchRead",
        "type": "object"
      },
      "Search": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "search",
            "title": "Action",
            "type": "string"
          },
          "captured_after": {
            "anyOf": [
              {
                "type": "number"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Captured After"
          },
          "captured_before": {
            "anyOf": [
              {
                "type": "number"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Captured Before"
          },
          "cursor": {
            "default": "",
            "maxLength": 2000,
            "title": "Cursor",
            "type": "string"
          },
          "history": {
            "default": false,
            "title": "History",
            "type": "boolean"
          },
          "kind": {
            "default": "",
            "title": "Kind",
            "type": "string"
          },
          "limit": {
            "default": 8,
            "maximum": 50,
            "minimum": 1,
            "title": "Limit",
            "type": "integer"
          },
          "match": {
            "default": "terms",
            "enum": [
              "terms",
              "phrase",
              "any"
            ],
            "title": "Match",
            "type": "string"
          },
          "max_chars": {
            "default": 8000,
            "description": "max_chars 可省略，默认 8000，范围 2000–24000。搜索按整页计；只要少量候选请减小 limit。",
            "maximum": 24000,
            "minimum": 2000,
            "title": "Max Chars",
            "type": "integer"
          },
          "project_id": {
            "default": "",
            "title": "Project Id",
            "type": "string"
          },
          "query": {
            "default": "",
            "maxLength": 500,
            "title": "Query",
            "type": "string"
          },
          "task_id": {
            "default": "",
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "action"
        ],
        "title": "Search",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "request": {
        "discriminator": {
          "mapping": {
            "cohort": "#/$defs/Cohort",
            "evaluation": "#/$defs/EvaluationRead",
            "fetch": "#/$defs/Fetch",
            "inspect": "#/$defs/Inspect",
            "research": "#/$defs/ResearchRead",
            "search": "#/$defs/Search"
          },
          "propertyName": "action"
        },
        "oneOf": [
          {
            "$ref": "#/$defs/Search"
          },
          {
            "$ref": "#/$defs/Fetch"
          },
          {
            "$ref": "#/$defs/Inspect"
          },
          {
            "$ref": "#/$defs/Cohort"
          },
          {
            "$ref": "#/$defs/ResearchRead"
          },
          {
            "$ref": "#/$defs/EvaluationRead"
          }
        ],
        "title": "Request"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      }
    },
    "required": [
      "request"
    ],
    "title": "read_knowledgeArguments",
    "type": "object"
  },
  "output": {
    "$defs": {
      "AssetRef": {
        "additionalProperties": true,
        "properties": {
          "captured_at": {
            "title": "Captured At",
            "type": "number"
          },
          "kind": {
            "title": "Kind",
            "type": "string"
          },
          "raw_sha256": {
            "title": "Raw Sha256",
            "type": "string"
          },
          "source_id": {
            "title": "Source Id",
            "type": "string"
          },
          "title": {
            "title": "Title",
            "type": "string"
          },
          "version_id": {
            "title": "Version Id",
            "type": "string"
          }
        },
        "required": [
          "version_id",
          "source_id",
          "title",
          "raw_sha256",
          "captured_at",
          "kind"
        ],
        "title": "AssetRef",
        "type": "object"
      },
      "FetchResult": {
        "additionalProperties": true,
        "properties": {
          "asset": {
            "$ref": "#/$defs/AssetRef"
          },
          "citation": {
            "title": "Citation",
            "type": "string"
          },
          "kind": {
            "const": "fetch",
            "default": "fetch",
            "title": "Kind",
            "type": "string"
          },
          "next_start": {
            "anyOf": [
              {
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "title": "Next Start"
          },
          "status": {
            "const": "ok",
            "default": "ok",
            "title": "Status",
            "type": "string"
          },
          "text": {
            "title": "Text",
            "type": "string"
          },
          "truncated": {
            "title": "Truncated",
            "type": "boolean"
          }
        },
        "required": [
          "asset",
          "text",
          "next_start",
          "truncated",
          "citation"
        ],
        "title": "FetchResult",
        "type": "object"
      },
      "Hit": {
        "additionalProperties": false,
        "properties": {
          "asset": {
            "$ref": "#/$defs/AssetRef"
          },
          "citation": {
            "title": "Citation",
            "type": "string"
          },
          "end": {
            "title": "End",
            "type": "integer"
          },
          "excerpt": {
            "title": "Excerpt",
            "type": "string"
          },
          "match_reason": {
            "title": "Match Reason",
            "type": "string"
          },
          "passages": {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "title": "Passages",
            "type": "array"
          },
          "reading": {
            "additionalProperties": true,
            "title": "Reading",
            "type": "object"
          },
          "start": {
            "title": "Start",
            "type": "integer"
          }
        },
        "required": [
          "asset",
          "excerpt",
          "start",
          "end",
          "citation",
          "match_reason"
        ],
        "title": "Hit",
        "type": "object"
      },
      "InspectResult": {
        "additionalProperties": false,
        "properties": {
          "comparison": {
            "anyOf": [
              {
                "additionalProperties": true,
                "type": "object"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Comparison"
          },
          "count": {
            "title": "Count",
            "type": "integer"
          },
          "items": {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "title": "Items",
            "type": "array"
          },
          "kind": {
            "const": "inspect",
            "default": "inspect",
            "title": "Kind",
            "type": "string"
          },
          "next_offset": {
            "anyOf": [
              {
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "title": "Next Offset"
          },
          "readback": {
            "additionalProperties": true,
            "title": "Readback",
            "type": "object"
          },
          "scope": {
            "default": "literal_or_structural_hints_not_complete_reading",
            "title": "Scope",
            "type": "string"
          },
          "status": {
            "const": "ok",
            "default": "ok",
            "title": "Status",
            "type": "string"
          },
          "total_chars": {
            "title": "Total Chars",
            "type": "integer"
          },
          "unit": {
            "default": "unicode_code_point_half_open",
            "title": "Unit",
            "type": "string"
          },
          "version_id": {
            "title": "Version Id",
            "type": "string"
          }
        },
        "required": [
          "version_id",
          "total_chars",
          "count",
          "items",
          "next_offset",
          "readback"
        ],
        "title": "InspectResult",
        "type": "object"
      },
      "ResearchResult": {
        "additionalProperties": true,
        "properties": {
          "items": {
            "items": {
              "additionalProperties": true,
              "type": "object"
            },
            "title": "Items",
            "type": "array"
          },
          "kind": {
            "const": "research",
            "default": "research",
            "title": "Kind",
            "type": "string"
          },
          "read_only": {
            "default": true,
            "title": "Read Only",
            "type": "boolean"
          },
          "status": {
            "title": "Status",
            "type": "string"
          }
        },
        "required": [
          "status"
        ],
        "title": "ResearchResult",
        "type": "object"
      },
      "SearchResult": {
        "additionalProperties": false,
        "properties": {
          "budget_unit": {
            "default": "unicode_code_points_entire_response",
            "title": "Budget Unit",
            "type": "string"
          },
          "generation": {
            "default": 0,
            "title": "Generation",
            "type": "integer"
          },
          "items": {
            "items": {
              "$ref": "#/$defs/Hit"
            },
            "title": "Items",
            "type": "array"
          },
          "kind": {
            "const": "search",
            "default": "search",
            "title": "Kind",
            "type": "string"
          },
          "next_cursor": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Next Cursor"
          },
          "ranking": {
            "default": "title_phrase_then_term_hits_then_recency",
            "title": "Ranking",
            "type": "string"
          },
          "read_only": {
            "default": true,
            "title": "Read Only",
            "type": "boolean"
          },
          "status": {
            "default": "ok",
            "enum": [
              "ok",
              "not_initialized",
              "upgrade_required"
            ],
            "title": "Status",
            "type": "string"
          },
          "truncated": {
            "default": false,
            "title": "Truncated",
            "type": "boolean"
          },
          "unavailable_count": {
            "default": 0,
            "title": "Unavailable Count",
            "type": "integer"
          }
        },
        "title": "SearchResult",
        "type": "object"
      }
    },
    "anyOf": [
      {
        "$ref": "#/$defs/SearchResult"
      },
      {
        "$ref": "#/$defs/FetchResult"
      },
      {
        "$ref": "#/$defs/ResearchResult"
      },
      {
        "$ref": "#/$defs/InspectResult"
      }
    ]
  }
}
```

## record_research_candidates_tool

把 Agent 已决定执行的低层发现纳入同一候选池；不指定后续工具或轮次。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "candidates": {
        "description": "本次已获得的候选对象。普通登记保存不可逆候选ID；宿主批次另保留公开URL、标题与真实host_reference，供后续正文获取；实际可见文字可附visible_text、visible_scope(excerpt/page_text)、truncated和带时区retrieved_at，保存host_snapshot而非全文；不保存凭据。",
        "items": {
          "additionalProperties": true,
          "type": "object"
        },
        "title": "Candidates",
        "type": "array"
      },
      "host_batch_id": {
        "default": "",
        "description": "可选既有宿主批次ID；无须搜索前登记。宿主工具交回时可留空并提供实际query，candidates保留真实host_reference。宿主声明不冒充KR原生取证。",
        "title": "Host Batch Id",
        "type": "string"
      },
      "host_outcome": {
        "default": "",
        "description": "宿主结果语义。非空候选默认results；空候选必须显式no_results（已确认零命中）或unavailable（工具没有可用载荷/故障），后者不会记作搜索成功。",
        "enum": [
          "",
          "results",
          "no_results",
          "unavailable"
        ],
        "title": "Host Outcome",
        "type": "string"
      },
      "intent_label": {
        "default": "",
        "description": "查询意图标签，例如 implementation、counterexample、user_experience。",
        "title": "Intent Label",
        "type": "string"
      },
      "language": {
        "default": "",
        "description": "本次查询语言标签，例如 zh、en 或 mixed。",
        "title": "Language",
        "type": "string"
      },
      "query": {
        "default": "",
        "description": "本次实际查询。普通候选仅存HMAC指纹；宿主结果无预登记批次时必填，显式批次保存该查询和公开引用。勿传凭据或个人敏感信息。",
        "title": "Query",
        "type": "string"
      },
      "receipt_id": {
        "default": "",
        "description": "刚完成的显式 research_task_id 工具调用返回的 research_receipt.receipt_id；缺失时仅记录为未核验候选。",
        "title": "Receipt Id",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "description": "kr_research 返回的研究任务 ID。",
        "title": "Research Task Id",
        "type": "string"
      },
      "source_ecology": {
        "description": "候选来自的来源生态。",
        "title": "Source Ecology",
        "type": "string"
      },
      "tool": {
        "description": "本次发现候选所用工具。",
        "title": "Tool",
        "type": "string"
      }
    },
    "required": [
      "research_task_id",
      "source_ecology",
      "tool",
      "candidates"
    ],
    "title": "record_research_candidates_toolArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## review_research_progress

指出尚未被记录的证据缺口；这是停止审阅，不命令 Agent 使用任何平台、语言或工具。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "additionalProperties": false,
    "properties": {
      "phase": {
        "description": "低频审阅阶段。",
        "enum": [
          "after_archaeology",
          "after_first_candidates",
          "before_delivery"
        ],
        "title": "Phase",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_task_id": {
        "description": "kr_research 返回的研究任务 ID。",
        "title": "Research Task Id",
        "type": "string"
      }
    },
    "required": [
      "research_task_id",
      "phase"
    ],
    "title": "review_research_progressArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## search_academic

开放学术资料和元数据搜索。

返回 title/authors/year/doi/url/source/oa_status/abstract/full_text_status/access_mode 等字段。
只获取公开元数据和开放全文线索，不绕过登录、验证码、付费墙、文献传递或机构授权。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "limit": {
        "default": 5,
        "description": "文献目标数；保留各来源的分页信息。",
        "minimum": 1,
        "title": "Limit",
        "type": "integer"
      },
      "options": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "默认只查书目摘要和raw.fulltext_ref固定文献卡；把version_id传给get_content_detail.academic_reference取全文。PubScholar/NSTRS返回pending_discoveries任务，完成后从get_task_status读取卡片；metadata.filtered_candidates/additional_candidates可回查词面筛选与批次溢出。provider_outcomes.continuation给源内接续参数，source_offset翻页须保持limit不变，source_cursor可直接使用。file导入须approved_input_root及input_sha256。resolve_fulltext=true（兼容 need_fulltext）提交独立正文任务，发现立即返回；按任务ID查询完成后读取证据，fulltext_top_k 按当前候选数提交，每5篇一组；has_readable_fulltext 避免重复读取。api_parallelism 控制公开API小批并行（默认3，上限4），有费用来源不预发；provider_status仅本次来源摘要，完整目录按需查get_capabilities。max_provider_attempts、deadline_s 控制来源尝试与协作式时间预算，provider_offset 接续未执行来源；取消在来源间、浏览器等待和公共下载/处理检查；单次阻塞请求受超时约束。全文fulltext_deadline_s独立于发现deadline_s，默认600，上限3600。万方默认停用，保存 Key 或指定 provider 不会启用；本人核实费用后明确开启 WFDATA_ENABLED=true 且 authorized_sources 包含 wanfang 才自动补查。collections 指定授权集合，document_id 与 collection 定点读取元数据。",
        "title": "Options"
      },
      "provider": {
        "default": "auto",
        "description": "学术数据源名称。auto 按语言、学科和文献类型选择主入口与专业来源；显式值指定单个数据源。",
        "title": "Provider",
        "type": "string"
      },
      "query": {
        "description": "学术检索查询、DOI、arXiv 线索或用户提供的引用文本/文件线索。返回题名、作者、年份、DOI、摘要、开放全文状态等元数据。",
        "title": "Query",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "description": "可选的 kr_research 任务 ID；提供后返回 research_receipt。",
        "title": "Research Task Id",
        "type": "string"
      }
    },
    "required": [
      "query"
    ],
    "title": "search_academicArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## search_bilibili

B站视频搜索。

返回视频标题、URL、UP 主、简介、播放/互动数据、发布时间和平台元数据。
登录态、平台验证或页面结构变化可能导致结果为空或降级。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "feed": {
        "default": "keyword",
        "description": "关键词、热门视频、相关视频、热搜词。相关视频传 BV 号或分P链接，热门/热搜传空字符串。",
        "enum": [
          "keyword",
          "popular",
          "related",
          "trending"
        ],
        "title": "Feed",
        "type": "string"
      },
      "keyword": {
        "description": "B站搜索关键词。返回视频标题、URL、UP 主、简介、播放/互动数据和发布时间等元数据。",
        "title": "Keyword",
        "type": "string"
      },
      "page": {
        "default": 1,
        "description": "同关键词的来源页号；无结束信号时不声称穷尽。",
        "maximum": 1000,
        "minimum": 1,
        "title": "Page",
        "type": "integer"
      },
      "page_size": {
        "default": 10,
        "description": "目标视频数量；每页最多30。",
        "minimum": 1,
        "title": "Page Size",
        "type": "integer"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "description": "可选的 kr_research 任务 ID；提供后返回 research_receipt。",
        "title": "Research Task Id",
        "type": "string"
      }
    },
    "required": [
      "keyword"
    ],
    "title": "search_bilibiliArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## search_github_repositories

GitHub 仓库搜索。

返回公开仓库候选、元数据、README读取入口、覆盖和下一页；不获取正文。
gh与REST是同一只读API的传输。身份在请求前冻结，错误/空结果不切账号。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "limit": {
        "default": 10,
        "description": "返回仓库数量；每批最多20。",
        "minimum": 1,
        "title": "Limit",
        "type": "integer"
      },
      "page": {
        "default": 1,
        "description": "搜索页码；按next_page继续；仅GitHub前1000条窗口，不代表证据饱和。",
        "maximum": 1000,
        "minimum": 1,
        "title": "Page",
        "type": "integer"
      },
      "query": {
        "description": "GitHub仓库原生查询；保留限定词与上游排序，仅显式加公开范围，不自动扩词。返回元数据与README读取入口，不能当源码证据。",
        "title": "Query",
        "type": "string"
      },
      "refresh": {
        "default": false,
        "description": "显式重新联网；默认仅复用同身份、同查询的5分钟内结果。",
        "title": "Refresh",
        "type": "boolean"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "description": "可选的 kr_research 任务 ID；提供后返回 research_receipt。",
        "title": "Research Task Id",
        "type": "string"
      }
    },
    "required": [
      "query"
    ],
    "title": "search_github_repositoriesArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## search_public_catalog

公开目录检索与同对象跟进。search 用 query；latest/popular/browse 看列表；detail/author/replies 等用 object_id。续页原参数加 cursor=next_cursor。仅表示该窗口；正文按 version_id 用 read_knowledge 读。无登录、付费或站外兜底。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "PublicRequest": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "enum": [
              "latest",
              "popular",
              "jobs",
              "browse",
              "search",
              "detail",
              "answers",
              "replies",
              "history",
              "author",
              "topic",
              "episodes",
              "series",
              "playlist",
              "citations",
              "references",
              "compare",
              "releases"
            ],
            "title": "Action",
            "type": "string"
          },
          "cursor": {
            "default": "",
            "pattern": "^([0-9a-f]{32})?$",
            "title": "Cursor",
            "type": "string"
          },
          "limit": {
            "default": 10,
            "maximum": 50,
            "minimum": 1,
            "title": "Limit",
            "type": "integer"
          },
          "object_id": {
            "default": "",
            "maxLength": 500,
            "title": "Object Id",
            "type": "string"
          },
          "platform": {
            "enum": [
              "hn",
              "stackoverflow",
              "reddit",
              "apple_podcasts",
              "npm",
              "github",
              "sec",
              "wayback",
              "openalex",
              "bilibili",
              "v2ex",
              "youtube",
              "nowcoder",
              "nowcoder_feed",
              "nowcoder_jobs",
              "linkedin",
              "linkedin_posts",
              "douyin",
              "douyin_note",
              "xiaoyuzhou"
            ],
            "title": "Platform",
            "type": "string"
          },
          "query": {
            "default": "",
            "maxLength": 300,
            "title": "Query",
            "type": "string"
          },
          "region": {
            "default": "",
            "maxLength": 100,
            "title": "Region",
            "type": "string"
          }
        },
        "required": [
          "platform",
          "action"
        ],
        "title": "PublicRequest",
        "type": "object",
        "x-kr-catalog": {
          "basis": "declared_not_probed",
          "limits": "anonymous_only_except_explicit_youtube_key; directory_is_not_body",
          "read": "read_knowledge:fetch(version_id)",
          "resume": "repeat_same_request_with_next_cursor",
          "routes": {
            "apple_podcasts": [
              "search",
              "popular",
              "detail",
              "episodes"
            ],
            "bilibili": [
              "popular",
              "author",
              "series",
              "replies"
            ],
            "douyin": [
              "browse",
              "search",
              "detail",
              "author",
              "topic"
            ],
            "douyin_note": [
              "browse",
              "search",
              "detail"
            ],
            "github": [
              "releases",
              "history",
              "compare",
              "replies"
            ],
            "hn": [
              "search",
              "latest",
              "popular",
              "jobs",
              "author",
              "detail",
              "replies"
            ],
            "linkedin": [
              "browse",
              "search",
              "detail"
            ],
            "linkedin_posts": [
              "search",
              "detail"
            ],
            "nowcoder": [
              "browse",
              "search",
              "detail",
              "replies"
            ],
            "nowcoder_feed": [
              "browse",
              "search",
              "detail",
              "replies"
            ],
            "nowcoder_jobs": [
              "browse",
              "search",
              "detail"
            ],
            "npm": [
              "search",
              "detail",
              "history"
            ],
            "openalex": [
              "detail",
              "citations",
              "references"
            ],
            "reddit": [
              "search",
              "latest",
              "popular",
              "author",
              "detail",
              "replies"
            ],
            "sec": [
              "history",
              "detail"
            ],
            "stackoverflow": [
              "search",
              "latest",
              "detail",
              "answers",
              "replies",
              "history"
            ],
            "v2ex": [
              "author",
              "replies"
            ],
            "wayback": [
              "history"
            ],
            "xiaoyuzhou": [
              "browse",
              "search",
              "detail",
              "author"
            ],
            "youtube": [
              "author",
              "series",
              "playlist"
            ]
          },
          "tool": "search_public_catalog"
        }
      },
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "request": {
        "$ref": "#/$defs/PublicRequest"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "title": "Research Task Id",
        "type": "string"
      }
    },
    "required": [
      "request"
    ],
    "title": "search_public_catalogArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## search_recruitment

搜索国内招聘平台职位。

返回国内招聘平台职位标题、URL、公司或社区信息、摘要、城市过滤结果和平台元数据。
脉脉搜索本人登录后可见的社区讨论；用 get_content_detail 读正文，include_comments=true 按需读可见评论。它不是职位列表，搜索翻页不作承诺。
智联已退出主动采集入口，暂不投入反复真人验证；职位来源为 BOSS 和猎聘。
登录态、平台页面变化、反爬或公开入口下线可能导致降级、回退或结果为空。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "boss_filters": {
        "anyOf": [
          {
            "additionalProperties": {
              "type": "string"
            },
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "仅 BOSS 站内：experience、degree、industry、salary，使用站内已确认的数字筛选值。回读网址仅说明参数保留，不证明每个岗位符合。",
        "title": "Boss Filters"
      },
      "city": {
        "default": "",
        "description": "城市中文名；不限城市时留空。",
        "title": "City",
        "type": "string"
      },
      "keyword": {
        "description": "职位关键词。返回职位标题、URL、公司或社区信息、摘要和平台元数据。",
        "title": "Keyword",
        "type": "string"
      },
      "limit": {
        "default": 10,
        "description": "目标职位数量；只支持一页的来源会标明。",
        "minimum": 1,
        "title": "Limit",
        "type": "integer"
      },
      "platform": {
        "description": "招聘/社区来源：boss、liepin、maimai、v2ex。脉脉返回社区讨论。",
        "enum": [
          "boss",
          "liepin",
          "maimai",
          "v2ex"
        ],
        "title": "Platform",
        "type": "string"
      },
      "public_only": {
        "default": false,
        "description": "只查公开岗位或讨论线索，不启动站内登录。",
        "title": "Public Only",
        "type": "boolean"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "description": "所属 kr_research 任务 ID；提供后记录本次招聘调用与结果回执。",
        "title": "Research Task Id",
        "type": "string"
      },
      "v2ex_node": {
        "default": "jobs",
        "description": "V2EX 默认 jobs；hot 热门，latest 最新，也可指定节点名。",
        "pattern": "^[a-zA-Z0-9_]{1,40}$",
        "title": "V2Ex Node",
        "type": "string"
      },
      "v2ex_offset": {
        "default": 0,
        "description": "V2EX 页内续取：岗位用 continuation.offset，社区用 metadata.continuation.v2ex_offset。与页码一起传回。",
        "minimum": 0,
        "title": "V2Ex Offset",
        "type": "integer"
      },
      "v2ex_page": {
        "default": 1,
        "description": "V2EX 分页：沿用原节点与筛选；岗位用 continuation.page，社区用 metadata.continuation.v2ex_page。",
        "minimum": 1,
        "title": "V2Ex Page",
        "type": "integer"
      }
    },
    "required": [
      "platform",
      "keyword"
    ],
    "title": "search_recruitmentArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## search_wechat_articles

微信公开文章发现。默认优先公共索引，按需补微信读书；候选统一登记，来源错误独立保留。

确认原文URL后由get_content_detail读取；未解析卡片不是正文。账号名仅为线索。
微信读书借用日常Chrome的现有会话，不导出Cookie，不承诺全历史，正文/OCR另行请求。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "account_hint": {
        "default": "",
        "description": "公众号名称线索，不是严格账号限定；不会暗中去掉该线索扩搜。",
        "title": "Account Hint",
        "type": "string"
      },
      "freshness": {
        "default": "",
        "description": "公共搜索时间约束；微信读书不支持时明确标未应用。",
        "enum": [
          "",
          "day",
          "week",
          "month",
          "year"
        ],
        "title": "Freshness",
        "type": "string"
      },
      "limit": {
        "default": 10,
        "description": "展示候选上限；其余候选继续登记公共目录。",
        "minimum": 1,
        "title": "Limit",
        "type": "integer"
      },
      "page": {
        "default": 1,
        "description": "兼容参数固定1；来源接续建议见metadata.continuations，不代表全微信。",
        "maximum": 1,
        "minimum": 1,
        "title": "Page",
        "type": "integer"
      },
      "query": {
        "description": "公众号文章主题；发现只返回候选，正文需get_content_detail。",
        "title": "Query",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "description": "可选研究任务ID，关联候选及证据。",
        "title": "Research Task Id",
        "type": "string"
      },
      "source": {
        "default": "auto",
        "description": "auto=先搜公共索引，相关候选不足时补微信读书；web只公共索引，weread只搜公众号文章；未登录仅阻断该来源，不自动扫码。",
        "enum": [
          "auto",
          "web",
          "weread"
        ],
        "title": "Source",
        "type": "string"
      },
      "timeout_s": {
        "default": 40,
        "description": "发现整体时限；已取得候选保留，未执行来源显式说明。",
        "maximum": 120,
        "minimum": 1,
        "title": "Timeout S",
        "type": "number"
      }
    },
    "required": [
      "query"
    ],
    "title": "search_wechat_articlesArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## search_xiaohongshu

小红书笔记搜索。

返回笔记标题、URL、作者、摘要、图文/视频类型和平台元数据。
这是站内搜索。只找公开候选时可用 kr_web_search 配合 include_domains=["xiaohongshu.com"]，无须浏览器。
依赖可用登录态和平台页面状态；验证、冷却或反爬会导致降级、跳过或结果为空。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "author_id": {
        "default": "",
        "description": "仅 author 使用已核实的作者 ID。",
        "pattern": "^([a-f0-9]{24})?$",
        "title": "Author Id",
        "type": "string"
      },
      "keyword": {
        "description": "小红书搜索关键词。返回笔记标题、URL、作者、摘要、图文/视频类型和平台元数据。",
        "title": "Keyword",
        "type": "string"
      },
      "limit": {
        "default": 10,
        "description": "站内跨批目标数量；公开索引按来源窗口。",
        "minimum": 1,
        "title": "Limit",
        "type": "integer"
      },
      "listing": {
        "default": "search",
        "description": "search 综合、latest 最新；feed 可见发现页、author 公开作者页的笔记列表，后两者 keyword 传空。",
        "enum": [
          "search",
          "latest",
          "feed",
          "author"
        ],
        "title": "Listing",
        "type": "string"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "description": "可选的 kr_research 任务 ID；提供后返回 research_receipt。",
        "title": "Research Task Id",
        "type": "string"
      },
      "search_type": {
        "default": "all",
        "description": "public_index 仅公开笔记链接，不打开浏览器。内容类型过滤。all/normal 为综合，image 为图文，video 为视频，force_probe 为低频诊断探测。",
        "enum": [
          "all",
          "image",
          "video",
          "normal",
          "force_probe",
          "public_index"
        ],
        "title": "Search Type",
        "type": "string"
      }
    },
    "required": [
      "keyword"
    ],
    "title": "search_xiaohongshuArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## search_youtube

YouTube 公开视频搜索。

返回视频标题、URL、频道、摘要、发布时间和平台元数据。
有密钥时使用官方 API，未配置时读取公开搜索首页的视频卡片；不访问未公开、会员或地区受限内容。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "keyword": {
        "description": "YouTube 视频搜索关键词。返回公开视频标题、URL、频道、摘要、发布时间等元数据。",
        "title": "Keyword",
        "type": "string"
      },
      "limit": {
        "default": 10,
        "description": "返回视频数量；官方渠道每批最多25。",
        "minimum": 1,
        "title": "Limit",
        "type": "integer"
      },
      "page_token": {
        "default": "",
        "description": "上次next_page_token；保持相同关键词，不根据短页判断穷尽。",
        "maxLength": 4096,
        "title": "Page Token",
        "type": "string"
      },
      "public_only": {
        "default": false,
        "description": "只搜公开首页，无需密钥，不接受 API 翻页令牌。",
        "title": "Public Only",
        "type": "boolean"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "description": "可选的 kr_research 任务 ID；提供后返回 research_receipt。",
        "title": "Research Task Id",
        "type": "string"
      }
    },
    "required": [
      "keyword"
    ],
    "title": "search_youtubeArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## search_zhihu

知乎内容搜索。

返回可见回答、文章、问题或视频条目的标题、URL、摘要、作者、类型和平台元数据。
通过Browser Link读取本人获准可见的搜索页；未登录、访问限制、结构变化与确证空结果分别返回。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "ResearchContext": {
        "additionalProperties": false,
        "properties": {
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "exploration_id": {
            "default": "",
            "maxLength": 128,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "requirement_id": {
            "default": "",
            "maxLength": 128,
            "title": "Requirement Id",
            "type": "string"
          }
        },
        "title": "ResearchContext",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "keyword": {
        "description": "知乎搜索关键词。返回可见回答、文章、问题或视频条目的标题、URL、摘要、作者和类型；正文需按URL取详情。",
        "title": "Keyword",
        "type": "string"
      },
      "limit": {
        "default": 10,
        "description": "返回条目数量。",
        "maximum": 20,
        "minimum": 1,
        "title": "Limit",
        "type": "integer"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      },
      "research_context": {
        "anyOf": [
          {
            "$ref": "#/$defs/ResearchContext"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "description": "可选的研究意图关联：action_id与question_id/requirement_id，或预先登记的exploration_id；不填保持未关联。"
      },
      "research_task_id": {
        "default": "",
        "description": "可选的 kr_research 任务 ID；提供后返回 research_receipt。",
        "title": "Research Task Id",
        "type": "string"
      }
    },
    "required": [
      "keyword"
    ],
    "title": "search_zhihuArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```

## update_research

按需维护研究记录或评测，不是搜索或交付许可。选择claim/审阅动作时才需声明同任务task_purpose及固定依赖；report_review绑定正文SHA256和baseline。action=evaluation维护现有题库。request_id幂等、expected_revision防并发；程序核身份与缺口，语义判断由Agent负责。

```json
{
  "error": {
    "$defs": {
      "AgentError": {
        "properties": {
          "automatic_investigation": {
            "anyOf": [
              {
                "type": "boolean"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Automatic Investigation"
          },
          "code": {
            "title": "Code",
            "type": "string"
          },
          "contract_tool": {
            "default": "get_capabilities",
            "title": "Contract Tool",
            "type": "string"
          },
          "execution_state": {
            "default": "unknown",
            "title": "Execution State",
            "type": "string"
          },
          "fields": {
            "items": {
              "$ref": "#/$defs/FieldIssue"
            },
            "title": "Fields",
            "type": "array"
          },
          "layer": {
            "default": "application",
            "title": "Layer",
            "type": "string"
          },
          "next_action": {
            "default": "Inspect the task/result before repeating a command.",
            "title": "Next Action",
            "type": "string"
          },
          "request_id": {
            "anyOf": [
              {
                "type": "string"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Request Id"
          },
          "retryable": {
            "default": false,
            "title": "Retryable",
            "type": "boolean"
          }
        },
        "required": [
          "code"
        ],
        "title": "AgentError",
        "type": "object"
      },
      "FieldIssue": {
        "properties": {
          "constraint": {
            "title": "Constraint",
            "type": "string"
          },
          "field": {
            "title": "Field",
            "type": "string"
          },
          "message": {
            "title": "Message",
            "type": "string"
          }
        },
        "required": [
          "field",
          "constraint",
          "message"
        ],
        "title": "FieldIssue",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "error": {
        "$ref": "#/$defs/AgentError"
      },
      "execution_owner": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Execution Owner"
      },
      "runtime": {
        "anyOf": [
          {
            "additionalProperties": true,
            "type": "object"
          },
          {
            "type": "null"
          }
        ],
        "default": null,
        "title": "Runtime"
      },
      "status": {
        "default": "error",
        "title": "Status",
        "type": "string"
      }
    },
    "required": [
      "error"
    ],
    "title": "ErrorResponse",
    "type": "object"
  },
  "input": {
    "$defs": {
      "AlternativesWrite": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "alternatives_review",
            "title": "Action",
            "type": "string"
          },
          "claim_id": {
            "default": "",
            "description": "空值审阅任务级替代问题；否则绑定当前关键命题。",
            "maxLength": 128,
            "title": "Claim Id",
            "type": "string"
          },
          "claim_revision": {
            "default": 0,
            "minimum": 0,
            "title": "Claim Revision",
            "type": "integer"
          },
          "disposition": {
            "enum": [
              "compared",
              "reused",
              "not_found",
              "blocked",
              "deferred",
              "not_applicable"
            ],
            "title": "Disposition",
            "type": "string"
          },
          "evidence_refs": {
            "items": {
              "$ref": "#/$defs/Locator"
            },
            "maxItems": 40,
            "title": "Evidence Refs",
            "type": "array"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "options": {
            "description": "同一任务上的替代方案及结果：区分宣称、适用性、实测。",
            "items": {
              "type": "string"
            },
            "maxItems": 40,
            "title": "Options",
            "type": "array"
          },
          "rationale": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Rationale",
            "type": "string"
          },
          "record_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Record Id",
            "type": "string"
          },
          "reopen_conditions": {
            "default": "",
            "maxLength": 2000,
            "title": "Reopen Conditions",
            "type": "string"
          },
          "reuse_id": {
            "default": "",
            "maxLength": 128,
            "title": "Reuse Id",
            "type": "string"
          },
          "search_scope": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Search Scope",
            "type": "string"
          },
          "task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "task_id",
          "record_id",
          "action",
          "disposition",
          "rationale",
          "search_scope"
        ],
        "title": "AlternativesWrite",
        "type": "object"
      },
      "AttemptWrite": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "attempt",
            "title": "Action",
            "type": "string"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "rationale": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Rationale",
            "type": "string"
          },
          "receipt_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Receipt Id",
            "type": "string"
          },
          "record_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Record Id",
            "type": "string"
          },
          "requirement_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Requirement Id",
            "type": "string"
          },
          "requirement_revision": {
            "minimum": 1,
            "title": "Requirement Revision",
            "type": "integer"
          },
          "task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "task_id",
          "record_id",
          "action",
          "requirement_id",
          "requirement_revision",
          "receipt_id",
          "rationale"
        ],
        "title": "AttemptWrite",
        "type": "object"
      },
      "ClaimWrite": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "claim",
            "title": "Action",
            "type": "string"
          },
          "applicability": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Applicability",
            "type": "string"
          },
          "basis": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Basis",
            "type": "string"
          },
          "claim_type": {
            "enum": [
              "fact",
              "explanation",
              "recommendation",
              "hypothesis",
              "comparison",
              "novelty"
            ],
            "title": "Claim Type",
            "type": "string"
          },
          "content_scope": {
            "default": "",
            "maxLength": 500,
            "title": "Content Scope",
            "type": "string"
          },
          "counterevidence_effect": {
            "default": "unreviewed",
            "enum": [
              "unreviewed",
              "limits",
              "overturns",
              "no_change"
            ],
            "title": "Counterevidence Effect",
            "type": "string"
          },
          "counterevidence_reason": {
            "default": "",
            "description": "解释反证针对哪个命题、适用性与强度；引用不等于已处置。",
            "maxLength": 2000,
            "title": "Counterevidence Reason",
            "type": "string"
          },
          "counterevidence_refs": {
            "items": {
              "$ref": "#/$defs/Locator"
            },
            "maxItems": 40,
            "title": "Counterevidence Refs",
            "type": "array"
          },
          "dependencies": {
            "items": {
              "$ref": "#/$defs/Dependency"
            },
            "maxItems": 40,
            "title": "Dependencies",
            "type": "array"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "importance": {
            "default": "high",
            "enum": [
              "high",
              "normal"
            ],
            "title": "Importance",
            "type": "string"
          },
          "information_roles": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Information Roles",
            "type": "array"
          },
          "languages": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Languages",
            "type": "array"
          },
          "populations": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Populations",
            "type": "array"
          },
          "question_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Question Id",
            "type": "string"
          },
          "question_relation": {
            "default": "background",
            "description": "显式声明本命题如何回答问题；未声明不自动填覆盖。",
            "enum": [
              "background",
              "supports",
              "supports_with_limits",
              "contradicts",
              "uncertain"
            ],
            "title": "Question Relation",
            "type": "string"
          },
          "record_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Record Id",
            "type": "string"
          },
          "regions": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Regions",
            "type": "array"
          },
          "requirement_ids": {
            "description": "显式复用本次评审的需求ID，绑定当时需求版本；不改变取得状态。",
            "items": {
              "type": "string"
            },
            "maxItems": 40,
            "title": "Requirement Ids",
            "type": "array"
          },
          "support_assessment": {
            "default": "unreviewed",
            "description": "Codex对相关性、可信度及交叉验证的声明；basis说明理由，程序不判真。",
            "enum": [
              "unreviewed",
              "supports",
              "supports_with_limits",
              "insufficient"
            ],
            "title": "Support Assessment",
            "type": "string"
          },
          "task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          },
          "text": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Text",
            "type": "string"
          },
          "time_scope": {
            "default": "",
            "maxLength": 500,
            "title": "Time Scope",
            "type": "string"
          },
          "uncertainty": {
            "default": "",
            "maxLength": 2000,
            "title": "Uncertainty",
            "type": "string"
          },
          "withdrawal_sets": {
            "description": "显式来源组/共同偏差组；后者不代表同源。程序不按域名自动合并。",
            "items": {
              "$ref": "#/$defs/WithdrawalSet"
            },
            "maxItems": 20,
            "title": "Withdrawal Sets",
            "type": "array"
          }
        },
        "required": [
          "task_id",
          "record_id",
          "action",
          "question_id",
          "text",
          "claim_type",
          "applicability",
          "basis"
        ],
        "title": "ClaimWrite",
        "type": "object"
      },
      "CoverageWrite": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "coverage",
            "title": "Action",
            "type": "string"
          },
          "covered_parts": {
            "items": {
              "type": "string"
            },
            "maxItems": 40,
            "minItems": 1,
            "title": "Covered Parts",
            "type": "array"
          },
          "evidence_refs": {
            "items": {
              "$ref": "#/$defs/Locator"
            },
            "maxItems": 40,
            "minItems": 1,
            "title": "Evidence Refs",
            "type": "array"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "partial": {
            "default": false,
            "title": "Partial",
            "type": "boolean"
          },
          "rationale": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Rationale",
            "type": "string"
          },
          "receipt_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Receipt Id",
            "type": "string"
          },
          "record_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Record Id",
            "type": "string"
          },
          "requirement_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Requirement Id",
            "type": "string"
          },
          "requirement_revision": {
            "minimum": 1,
            "title": "Requirement Revision",
            "type": "integer"
          },
          "task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "task_id",
          "record_id",
          "action",
          "requirement_id",
          "requirement_revision",
          "receipt_id",
          "rationale",
          "evidence_refs",
          "covered_parts"
        ],
        "title": "CoverageWrite",
        "type": "object"
      },
      "Dependency": {
        "additionalProperties": false,
        "properties": {
          "basis": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Basis",
            "type": "string"
          },
          "evidence_refs": {
            "items": {
              "$ref": "#/$defs/Locator"
            },
            "maxItems": 40,
            "title": "Evidence Refs",
            "type": "array"
          },
          "group_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Group Id",
            "type": "string"
          },
          "role": {
            "enum": [
              "necessary",
              "support",
              "background"
            ],
            "title": "Role",
            "type": "string"
          },
          "upstream_claim_id": {
            "default": "",
            "maxLength": 128,
            "title": "Upstream Claim Id",
            "type": "string"
          },
          "upstream_revision": {
            "default": 0,
            "minimum": 0,
            "title": "Upstream Revision",
            "type": "integer"
          }
        },
        "required": [
          "group_id",
          "role",
          "basis"
        ],
        "title": "Dependency",
        "type": "object"
      },
      "EvaluationWrite": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "evaluation",
            "default": "evaluation",
            "title": "Action",
            "type": "string"
          },
          "actor": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Actor",
            "type": "string"
          },
          "candidate_id": {
            "default": "",
            "maxLength": 128,
            "title": "Candidate Id",
            "type": "string"
          },
          "card": {
            "additionalProperties": true,
            "title": "Card",
            "type": "object"
          },
          "case_id": {
            "pattern": "^[A-Za-z0-9_.:-]{1,128}$",
            "title": "Case Id",
            "type": "string"
          },
          "change_id": {
            "default": "",
            "maxLength": 128,
            "title": "Change Id",
            "type": "string"
          },
          "context_id": {
            "default": "unknown",
            "maxLength": 128,
            "minLength": 1,
            "title": "Context Id",
            "type": "string"
          },
          "coverage_map": {
            "additionalProperties": true,
            "title": "Coverage Map",
            "type": "object"
          },
          "disposition": {
            "default": "",
            "enum": [
              "",
              "linked_existing_case",
              "rejected",
              "needs_evidence",
              "disputed"
            ],
            "title": "Disposition",
            "type": "string"
          },
          "evidence": {
            "items": {
              "type": "string"
            },
            "maxItems": 100,
            "minItems": 1,
            "title": "Evidence",
            "type": "array"
          },
          "expected_revision": {
            "minimum": 0,
            "title": "Expected Revision",
            "type": "integer"
          },
          "feedback_id": {
            "default": "",
            "maxLength": 128,
            "title": "Feedback Id",
            "type": "string"
          },
          "human": {
            "default": false,
            "title": "Human",
            "type": "boolean"
          },
          "mode": {
            "default": "apply",
            "enum": [
              "apply",
              "shadow"
            ],
            "title": "Mode",
            "type": "string"
          },
          "operation": {
            "enum": [
              "upsert",
              "state",
              "merge",
              "compensate",
              "lock",
              "unlock",
              "resolve_feedback",
              "review_candidate",
              "review_task_audit",
              "report_signal"
            ],
            "title": "Operation",
            "type": "string"
          },
          "patch": {
            "additionalProperties": true,
            "title": "Patch",
            "type": "object"
          },
          "reason": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Reason",
            "type": "string"
          },
          "reopen_when": {
            "default": "",
            "maxLength": 2000,
            "title": "Reopen When",
            "type": "string"
          },
          "request_id": {
            "pattern": "^[A-Za-z0-9_.:-]{1,128}$",
            "title": "Request Id",
            "type": "string"
          },
          "review": {
            "additionalProperties": true,
            "title": "Review",
            "type": "object"
          },
          "rule_version": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Rule Version",
            "type": "string"
          },
          "signal": {
            "additionalProperties": true,
            "title": "Signal",
            "type": "object"
          },
          "skill_version": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Skill Version",
            "type": "string"
          },
          "target_id": {
            "default": "",
            "maxLength": 128,
            "title": "Target Id",
            "type": "string"
          },
          "target_revision": {
            "default": 0,
            "minimum": 0,
            "title": "Target Revision",
            "type": "integer"
          },
          "task_key": {
            "default": "",
            "maxLength": 128,
            "title": "Task Key",
            "type": "string"
          }
        },
        "required": [
          "operation",
          "case_id",
          "expected_revision",
          "request_id",
          "actor",
          "rule_version",
          "skill_version",
          "reason",
          "evidence"
        ],
        "title": "EvaluationWrite",
        "type": "object"
      },
      "EvidenceRef": {
        "additionalProperties": false,
        "properties": {
          "end": {
            "exclusiveMinimum": 0,
            "title": "End",
            "type": "integer"
          },
          "role": {
            "default": "source_text",
            "maxLength": 80,
            "title": "Role",
            "type": "string"
          },
          "start": {
            "minimum": 0,
            "title": "Start",
            "type": "integer"
          },
          "version_id": {
            "pattern": "^[a-f0-9]{64}$",
            "title": "Version Id",
            "type": "string"
          }
        },
        "required": [
          "version_id",
          "start",
          "end"
        ],
        "title": "EvidenceRef",
        "type": "object"
      },
      "ExplorationDisposition": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "exploration_disposition",
            "title": "Action",
            "type": "string"
          },
          "disposition": {
            "enum": [
              "linked",
              "background",
              "discarded",
              "blocked"
            ],
            "title": "Disposition",
            "type": "string"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "exploration_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Exploration Id",
            "type": "string"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "rationale": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Rationale",
            "type": "string"
          },
          "receipt_ids": {
            "items": {
              "type": "string"
            },
            "maxItems": 100,
            "minItems": 1,
            "title": "Receipt Ids",
            "type": "array"
          },
          "record_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Record Id",
            "type": "string"
          },
          "task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "task_id",
          "record_id",
          "action",
          "exploration_id",
          "receipt_ids",
          "disposition",
          "rationale"
        ],
        "title": "ExplorationDisposition",
        "type": "object"
      },
      "ExplorationWrite": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "exploration",
            "title": "Action",
            "type": "string"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "purpose": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Purpose",
            "type": "string"
          },
          "record_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Record Id",
            "type": "string"
          },
          "task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "task_id",
          "record_id",
          "action",
          "purpose"
        ],
        "title": "ExplorationWrite",
        "type": "object"
      },
      "InvestigationWrite": {
        "additionalProperties": false,
        "description": "可修订调查笔记；不调度搜索，不宣布客观饱和。",
        "properties": {
          "action": {
            "const": "investigation",
            "title": "Action",
            "type": "string"
          },
          "analysis_unit": {
            "maxLength": 1000,
            "minLength": 1,
            "title": "Analysis Unit",
            "type": "string"
          },
          "changed_because": {
            "default": "",
            "maxLength": 2000,
            "title": "Changed Because",
            "type": "string"
          },
          "decision_use": {
            "maxLength": 1000,
            "minLength": 1,
            "title": "Decision Use",
            "type": "string"
          },
          "discriminating_evidence": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Discriminating Evidence",
            "type": "array"
          },
          "evidence_refs": {
            "items": {
              "$ref": "#/$defs/Locator"
            },
            "maxItems": 40,
            "title": "Evidence Refs",
            "type": "array"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "explanations": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Explanations",
            "type": "array"
          },
          "next_action": {
            "default": "",
            "maxLength": 1000,
            "title": "Next Action",
            "type": "string"
          },
          "next_action_reason": {
            "default": "",
            "maxLength": 1000,
            "title": "Next Action Reason",
            "type": "string"
          },
          "object_frame": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Object Frame",
            "type": "string"
          },
          "question_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Question Id",
            "type": "string"
          },
          "rationale": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Rationale",
            "type": "string"
          },
          "record_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Record Id",
            "type": "string"
          },
          "reopen_conditions": {
            "default": "",
            "maxLength": 2000,
            "title": "Reopen Conditions",
            "type": "string"
          },
          "selection_basis": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Selection Basis",
            "type": "string"
          },
          "state": {
            "default": "active",
            "enum": [
              "active",
              "sufficient_for_use",
              "desk_incomplete",
              "blocked",
              "needs_fieldwork",
              "deferred"
            ],
            "title": "State",
            "type": "string"
          },
          "task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          },
          "unresolved_questions": {
            "items": {
              "type": "string"
            },
            "maxItems": 40,
            "title": "Unresolved Questions",
            "type": "array"
          }
        },
        "required": [
          "task_id",
          "record_id",
          "action",
          "question_id",
          "decision_use",
          "analysis_unit",
          "object_frame",
          "selection_basis",
          "rationale"
        ],
        "title": "InvestigationWrite",
        "type": "object"
      },
      "LocalObservationWrite": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "local_observation",
            "title": "Action",
            "type": "string"
          },
          "approved_input_root": {
            "title": "Approved Input Root",
            "type": "string"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "input_path": {
            "title": "Input Path",
            "type": "string"
          },
          "input_sha256": {
            "pattern": "^[a-f0-9]{64}$",
            "title": "Input Sha256",
            "type": "string"
          },
          "method": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Method",
            "type": "string"
          },
          "record_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Record Id",
            "type": "string"
          },
          "task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          },
          "title": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Title",
            "type": "string"
          }
        },
        "required": [
          "task_id",
          "record_id",
          "action",
          "input_path",
          "approved_input_root",
          "input_sha256",
          "title",
          "method"
        ],
        "title": "LocalObservationWrite",
        "type": "object"
      },
      "Locator": {
        "additionalProperties": false,
        "properties": {
          "end": {
            "exclusiveMinimum": 0,
            "title": "End",
            "type": "integer"
          },
          "start": {
            "minimum": 0,
            "title": "Start",
            "type": "integer"
          },
          "version_id": {
            "pattern": "^[a-f0-9]{64}$",
            "title": "Version Id",
            "type": "string"
          }
        },
        "required": [
          "version_id",
          "start",
          "end"
        ],
        "title": "Locator",
        "type": "object"
      },
      "PurposeWrite": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "task_purpose",
            "title": "Action",
            "type": "string"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "purposes": {
            "items": {
              "enum": [
                "explanation",
                "comparison",
                "decision",
                "causal"
              ],
              "type": "string"
            },
            "maxItems": 4,
            "minItems": 1,
            "title": "Purposes",
            "type": "array"
          },
          "record_id": {
            "const": "purpose",
            "default": "purpose",
            "title": "Record Id",
            "type": "string"
          },
          "task_card": {
            "description": "同一目标任务：使用者、输入、期望结果、必要限制。",
            "maxLength": 2000,
            "minLength": 1,
            "title": "Task Card",
            "type": "string"
          },
          "task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "task_id",
          "action",
          "purposes",
          "task_card"
        ],
        "title": "PurposeWrite",
        "type": "object"
      },
      "ReportReviewWrite": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "report_review",
            "title": "Action",
            "type": "string"
          },
          "baseline": {
            "pattern": "^[a-f0-9]{64}$",
            "title": "Baseline",
            "type": "string"
          },
          "claim_ids": {
            "items": {
              "type": "string"
            },
            "maxItems": 100,
            "title": "Claim Ids",
            "type": "array"
          },
          "coverage_statement": {
            "description": "Codex反向核对报告关键结论覆盖的范围与限制。",
            "maxLength": 2000,
            "minLength": 1,
            "title": "Coverage Statement",
            "type": "string"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "record_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Record Id",
            "type": "string"
          },
          "report_sha256": {
            "description": "未附程序投影前的报告正文 UTF-8 SHA256。",
            "pattern": "^[a-f0-9]{64}$",
            "title": "Report Sha256",
            "type": "string"
          },
          "task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "task_id",
          "record_id",
          "action",
          "report_sha256",
          "baseline",
          "claim_ids",
          "coverage_statement"
        ],
        "title": "ReportReviewWrite",
        "type": "object"
      },
      "RequirementWrite": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "requirement",
            "title": "Action",
            "type": "string"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "question_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Question Id",
            "type": "string"
          },
          "rationale": {
            "default": "",
            "maxLength": 2000,
            "title": "Rationale",
            "type": "string"
          },
          "record_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Record Id",
            "type": "string"
          },
          "required": {
            "default": true,
            "title": "Required",
            "type": "boolean"
          },
          "required_parts": {
            "items": {
              "type": "string"
            },
            "maxItems": 40,
            "minItems": 1,
            "title": "Required Parts",
            "type": "array"
          },
          "semantic_condition": {
            "default": "",
            "maxLength": 2000,
            "title": "Semantic Condition",
            "type": "string"
          },
          "task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          },
          "text": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Text",
            "type": "string"
          },
          "waived": {
            "default": false,
            "title": "Waived",
            "type": "boolean"
          }
        },
        "required": [
          "task_id",
          "record_id",
          "action",
          "question_id",
          "text",
          "required_parts"
        ],
        "title": "RequirementWrite",
        "type": "object"
      },
      "ResearchWrite": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "enum": [
              "question",
              "link",
              "relation",
              "fold",
              "repair",
              "host_request",
              "scope",
              "assessment",
              "decision",
              "action"
            ],
            "title": "Action",
            "type": "string"
          },
          "action_id": {
            "default": "",
            "maxLength": 200,
            "title": "Action Id",
            "type": "string"
          },
          "applicability": {
            "default": "",
            "maxLength": 2000,
            "title": "Applicability",
            "type": "string"
          },
          "attempt_id": {
            "default": "",
            "maxLength": 200,
            "title": "Attempt Id",
            "type": "string"
          },
          "basis": {
            "default": "",
            "maxLength": 2000,
            "title": "Basis",
            "type": "string"
          },
          "candidate_id": {
            "default": "",
            "maxLength": 128,
            "title": "Candidate Id",
            "type": "string"
          },
          "claim_id": {
            "default": "",
            "maxLength": 128,
            "title": "Claim Id",
            "type": "string"
          },
          "closed": {
            "default": false,
            "title": "Closed",
            "type": "boolean"
          },
          "confidence": {
            "default": "declared",
            "enum": [
              "declared",
              "suspected",
              "confirmed"
            ],
            "title": "Confidence",
            "type": "string"
          },
          "content_scope": {
            "default": "",
            "maxLength": 500,
            "title": "Content Scope",
            "type": "string"
          },
          "counterevidence_refs": {
            "items": {
              "$ref": "#/$defs/EvidenceRef"
            },
            "title": "Counterevidence Refs",
            "type": "array"
          },
          "decision": {
            "default": "",
            "enum": [
              "",
              "continue",
              "stop",
              "defer"
            ],
            "title": "Decision",
            "type": "string"
          },
          "evidence_refs": {
            "items": {
              "$ref": "#/$defs/EvidenceRef"
            },
            "title": "Evidence Refs",
            "type": "array"
          },
          "family_id": {
            "default": "",
            "maxLength": 200,
            "title": "Family Id",
            "type": "string"
          },
          "folded": {
            "default": false,
            "title": "Folded",
            "type": "boolean"
          },
          "information_roles": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Information Roles",
            "type": "array"
          },
          "languages": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Languages",
            "type": "array"
          },
          "populations": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Populations",
            "type": "array"
          },
          "question_id": {
            "default": "",
            "maxLength": 128,
            "title": "Question Id",
            "type": "string"
          },
          "question_revision": {
            "default": 0,
            "minimum": 0,
            "title": "Question Revision",
            "type": "integer"
          },
          "rationale": {
            "default": "",
            "maxLength": 2000,
            "title": "Rationale",
            "type": "string"
          },
          "receipt_id": {
            "default": "",
            "maxLength": 128,
            "title": "Receipt Id",
            "type": "string"
          },
          "record_id": {
            "default": "",
            "maxLength": 128,
            "title": "Record Id",
            "type": "string"
          },
          "regions": {
            "items": {
              "type": "string"
            },
            "maxItems": 20,
            "title": "Regions",
            "type": "array"
          },
          "related_candidate_id": {
            "default": "",
            "maxLength": 128,
            "title": "Related Candidate Id",
            "type": "string"
          },
          "relation": {
            "default": "background",
            "enum": [
              "background",
              "supports",
              "supports_with_limits",
              "contradicts",
              "uncertain",
              "same_origin",
              "quotes",
              "independent"
            ],
            "title": "Relation",
            "type": "string"
          },
          "reopen_conditions": {
            "default": "",
            "maxLength": 2000,
            "title": "Reopen Conditions",
            "type": "string"
          },
          "required": {
            "default": true,
            "title": "Required",
            "type": "boolean"
          },
          "revision": {
            "default": 1,
            "minimum": 1,
            "title": "Revision",
            "type": "integer"
          },
          "supersedes": {
            "default": "",
            "maxLength": 128,
            "title": "Supersedes",
            "type": "string"
          },
          "task_id": {
            "maxLength": 96,
            "minLength": 1,
            "pattern": "^[A-Za-z0-9_-]+$",
            "title": "Task Id",
            "type": "string"
          },
          "text": {
            "default": "",
            "maxLength": 2000,
            "title": "Text",
            "type": "string"
          },
          "time_scope": {
            "default": "",
            "maxLength": 500,
            "title": "Time Scope",
            "type": "string"
          },
          "uncertainty": {
            "default": "",
            "maxLength": 2000,
            "title": "Uncertainty",
            "type": "string"
          },
          "unresolved_questions": {
            "items": {
              "type": "string"
            },
            "maxItems": 100,
            "title": "Unresolved Questions",
            "type": "array"
          },
          "version_id": {
            "default": "",
            "maxLength": 64,
            "title": "Version Id",
            "type": "string"
          }
        },
        "required": [
          "action",
          "task_id"
        ],
        "title": "ResearchWrite",
        "type": "object"
      },
      "WithdrawalSet": {
        "additionalProperties": false,
        "properties": {
          "basis": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Basis",
            "type": "string"
          },
          "group_ids": {
            "items": {
              "type": "string"
            },
            "maxItems": 40,
            "minItems": 2,
            "title": "Group Ids",
            "type": "array"
          },
          "kind": {
            "enum": [
              "same_origin",
              "shared_bias"
            ],
            "title": "Kind",
            "type": "string"
          },
          "label": {
            "maxLength": 200,
            "minLength": 1,
            "title": "Label",
            "type": "string"
          },
          "set_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Set Id",
            "type": "string"
          }
        },
        "required": [
          "set_id",
          "kind",
          "label",
          "group_ids",
          "basis"
        ],
        "title": "WithdrawalSet",
        "type": "object"
      },
      "WithdrawalWrite": {
        "additionalProperties": false,
        "properties": {
          "action": {
            "const": "withdrawal_review",
            "title": "Action",
            "type": "string"
          },
          "baseline": {
            "pattern": "^[a-f0-9]{64}$",
            "title": "Baseline",
            "type": "string"
          },
          "change": {
            "enum": [
              "changed",
              "unchanged",
              "weakened",
              "reversed",
              "unknown"
            ],
            "title": "Change",
            "type": "string"
          },
          "claim_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Claim Id",
            "type": "string"
          },
          "claim_revision": {
            "minimum": 1,
            "title": "Claim Revision",
            "type": "integer"
          },
          "conclusion": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Conclusion",
            "type": "string"
          },
          "expected_revision": {
            "anyOf": [
              {
                "minimum": 0,
                "type": "integer"
              },
              {
                "type": "null"
              }
            ],
            "default": null,
            "title": "Expected Revision"
          },
          "rationale": {
            "maxLength": 2000,
            "minLength": 1,
            "title": "Rationale",
            "type": "string"
          },
          "record_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Record Id",
            "type": "string"
          },
          "remaining_refs": {
            "items": {
              "$ref": "#/$defs/Locator"
            },
            "maxItems": 40,
            "title": "Remaining Refs",
            "type": "array"
          },
          "result_kind": {
            "enum": [
              "empirical",
              "hypothesis",
              "value",
              "unknown"
            ],
            "title": "Result Kind",
            "type": "string"
          },
          "scenario_id": {
            "maxLength": 128,
            "minLength": 1,
            "title": "Scenario Id",
            "type": "string"
          },
          "task_id": {
            "pattern": "^[A-Za-z0-9_-]{1,96}$",
            "title": "Task Id",
            "type": "string"
          }
        },
        "required": [
          "task_id",
          "record_id",
          "action",
          "claim_id",
          "claim_revision",
          "scenario_id",
          "baseline",
          "conclusion",
          "change",
          "rationale",
          "result_kind"
        ],
        "title": "WithdrawalWrite",
        "type": "object"
      }
    },
    "additionalProperties": false,
    "properties": {
      "request": {
        "discriminator": {
          "mapping": {
            "action": "#/$defs/ResearchWrite",
            "alternatives_review": "#/$defs/AlternativesWrite",
            "assessment": "#/$defs/ResearchWrite",
            "attempt": "#/$defs/AttemptWrite",
            "claim": "#/$defs/ClaimWrite",
            "coverage": "#/$defs/CoverageWrite",
            "decision": "#/$defs/ResearchWrite",
            "evaluation": "#/$defs/EvaluationWrite",
            "exploration": "#/$defs/ExplorationWrite",
            "exploration_disposition": "#/$defs/ExplorationDisposition",
            "fold": "#/$defs/ResearchWrite",
            "host_request": "#/$defs/ResearchWrite",
            "investigation": "#/$defs/InvestigationWrite",
            "link": "#/$defs/ResearchWrite",
            "local_observation": "#/$defs/LocalObservationWrite",
            "question": "#/$defs/ResearchWrite",
            "relation": "#/$defs/ResearchWrite",
            "repair": "#/$defs/ResearchWrite",
            "report_review": "#/$defs/ReportReviewWrite",
            "requirement": "#/$defs/RequirementWrite",
            "scope": "#/$defs/ResearchWrite",
            "task_purpose": "#/$defs/PurposeWrite",
            "withdrawal_review": "#/$defs/WithdrawalWrite"
          },
          "propertyName": "action"
        },
        "oneOf": [
          {
            "$ref": "#/$defs/ResearchWrite"
          },
          {
            "$ref": "#/$defs/RequirementWrite"
          },
          {
            "$ref": "#/$defs/AttemptWrite"
          },
          {
            "$ref": "#/$defs/CoverageWrite"
          },
          {
            "$ref": "#/$defs/ExplorationWrite"
          },
          {
            "$ref": "#/$defs/ExplorationDisposition"
          },
          {
            "$ref": "#/$defs/PurposeWrite"
          },
          {
            "$ref": "#/$defs/ClaimWrite"
          },
          {
            "$ref": "#/$defs/AlternativesWrite"
          },
          {
            "$ref": "#/$defs/WithdrawalWrite"
          },
          {
            "$ref": "#/$defs/ReportReviewWrite"
          },
          {
            "$ref": "#/$defs/LocalObservationWrite"
          },
          {
            "$ref": "#/$defs/InvestigationWrite"
          },
          {
            "$ref": "#/$defs/EvaluationWrite"
          }
        ],
        "title": "Request"
      },
      "request_id": {
        "default": "",
        "description": "可选的调用者动作ID。写动作重试必须沿用原ID；不同意图用新ID。查询旧回执用get_task_status(receipt_request_id=...)。",
        "maxLength": 128,
        "pattern": "^[A-Za-z0-9_-]*$",
        "title": "Request Id",
        "type": "string"
      }
    },
    "required": [
      "request"
    ],
    "title": "update_researchArguments",
    "type": "object"
  },
  "output": {
    "additionalProperties": true,
    "type": "object"
  }
}
```
