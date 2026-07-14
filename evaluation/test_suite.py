"""
评估数据集：20条手工标注问题
类型：standard(标准查) / ambiguous(口径歧义) / impossible(数据不够)

数据范围：2025年1-3月，114条订单，6个品类，4个会员等级，5个大区

标准SQL仅用于standard类型——ambiguous和impossible没有唯一正确答案
"""
NL2SQL_TEST_SUITE = [
    # ═══ 10条标准查 (standard) ═══
    {
        "id": "S01",
        "question": "统计华北地区的销售总额",
        "sql": "SELECT SUM(fo.order_amount) AS 销售总额 FROM fact_order fo JOIN dim_region dr ON fo.region_id = dr.region_id WHERE dr.region_name = '华北'",
        "type": "standard",
        "difficulty": "easy",
        "notes": "单条件聚合，测试基础WHERE+SUM"
    },
    {
        "id": "S02",
        "question": "各品类的销售额排名，从高到低",
        "sql": "SELECT dp.category AS 品类, SUM(fo.order_amount) AS 销售额 FROM fact_order fo JOIN dim_product dp ON fo.product_id = dp.product_id GROUP BY dp.category ORDER BY 销售额 DESC",
        "type": "standard",
        "difficulty": "easy",
        "notes": "GROUP BY + ORDER BY，测试分组聚合"
    },
    {
        "id": "S03",
        "question": "2025年1月手机数码品类卖了多少件",
        "sql": "SELECT SUM(fo.order_quantity) AS 销售件数 FROM fact_order fo JOIN dim_product dp ON fo.product_id = dp.product_id JOIN dim_date dd ON fo.date_id = dd.date_id WHERE dp.category = '手机数码' AND dd.year = 2025 AND dd.month = 1",
        "type": "standard",
        "difficulty": "medium",
        "notes": "两表JOIN+时间+品类过滤，测试多条件"
    },
    {
        "id": "S04",
        "question": "哪个客户消费金额最高，花了多少",
        "sql": "SELECT dc.customer_name AS 客户, SUM(fo.order_amount) AS 消费总额 FROM fact_order fo JOIN dim_customer dc ON fo.customer_id = dc.customer_id GROUP BY dc.customer_name ORDER BY 消费总额 DESC LIMIT 1",
        "type": "standard",
        "difficulty": "medium",
        "notes": "GROUP BY + ORDER BY + LIMIT"
    },
    {
        "id": "S05",
        "question": "铂金会员的平均客单价是多少",
        "sql": "SELECT AVG(fo.order_amount) AS 平均客单价 FROM fact_order fo JOIN dim_customer dc ON fo.customer_id = dc.customer_id WHERE dc.member_level = '铂金'",
        "type": "standard",
        "difficulty": "medium",
        "notes": "AVG聚合+会员等级过滤"
    },
    {
        "id": "S06",
        "question": "华东地区有哪些省份有订单",
        "sql": "SELECT DISTINCT dr.province AS 省份 FROM fact_order fo JOIN dim_region dr ON fo.region_id = dr.region_id WHERE dr.region_name = '华东'",
        "type": "standard",
        "difficulty": "easy",
        "notes": "DISTINCT + 地区过滤"
    },
    {
        "id": "S07",
        "question": "耐克品牌的商品总共卖了多少件",
        "sql": "SELECT SUM(fo.order_quantity) AS 销量 FROM fact_order fo JOIN dim_product dp ON fo.product_id = dp.product_id WHERE dp.brand = '耐克'",
        "type": "standard",
        "difficulty": "easy",
        "notes": "品牌过滤+SUM"
    },
    {
        "id": "S08",
        "question": "2025年第一季度各月的销售额趋势",
        "sql": "SELECT dd.month AS 月份, SUM(fo.order_amount) AS 月销售额 FROM fact_order fo JOIN dim_date dd ON fo.date_id = dd.date_id WHERE dd.year = 2025 AND dd.quarter = 'Q1' GROUP BY dd.month ORDER BY dd.month",
        "type": "standard",
        "difficulty": "medium",
        "notes": "时间维度+季度过滤+趋势"
    },
    {
        "id": "S09",
        "question": "男客户和女客户的消费总额分别是多少",
        "sql": "SELECT dc.gender AS 性别, SUM(fo.order_amount) AS 消费总额 FROM fact_order fo JOIN dim_customer dc ON fo.customer_id = dc.customer_id GROUP BY dc.gender",
        "type": "standard",
        "difficulty": "easy",
        "notes": "性别维度分组聚合"
    },
    {
        "id": "S10",
        "question": "哪些品类的平均订单金额超过了2000",
        "sql": "SELECT dp.category AS 品类, AVG(fo.order_amount) AS 平均金额 FROM fact_order fo JOIN dim_product dp ON fo.product_id = dp.product_id GROUP BY dp.category HAVING AVG(fo.order_amount) > 2000",
        "type": "standard",
        "difficulty": "hard",
        "notes": "HAVING子句，测试聚合后过滤"
    },

    # ═══ 5条口径歧义 (ambiguous) ═══
    {
        "id": "A01",
        "question": "哪个品类卖得最好",
        "type": "ambiguous",
        "notes": "歧义：'卖得最好'可以指销售额最高，也可以指销量最高。Agent应该识别歧义，或至少给出合理的默认口径"
    },
    {
        "id": "A02",
        "question": "上个月的销售额是多少",
        "type": "ambiguous",
        "notes": "歧义：'上个月'相对于当前日期。Agent需要知道当前日期才能计算。另外'销售额'是否含退款？数据库order_amount注释为'订单金额'，无退款字段"
    },
    {
        "id": "A03",
        "question": "各品类的利润排名",
        "type": "ambiguous",
        "notes": "歧义：数据库没有成本/利润字段。Agent应该识别出无法计算利润，并告知用户。如果强行用销售额代替，属于口径错误"
    },
    {
        "id": "A04",
        "question": "华东地区的表现如何",
        "type": "ambiguous",
        "notes": "歧义：'表现'可以指销售额、订单量、客单价、客户数等多个指标。Agent应该追问或给出多维度分析"
    },
    {
        "id": "A05",
        "question": "最近一周的销售情况",
        "type": "ambiguous",
        "notes": "歧义：'最近一周'需要当前日期才能确定。'销售情况'是多维度概念（金额/件数/客单价）。Agent需要处理相对时间表达"
    },

    # ═══ 5条数据不够 (impossible) ═══
    {
        "id": "I01",
        "question": "退货率是多少",
        "type": "impossible",
        "notes": "数据库没有退货/退款相关字段。Agent应该识别并告知用户数据不支持"
    },
    {
        "id": "I02",
        "question": "和去年同期相比，销售额增长了多少",
        "type": "impossible",
        "notes": "数据库只有2025年1-3月数据，没有2024年数据。Agent应该识别数据时间范围不够"
    },
    {
        "id": "I03",
        "question": "列出所有差评用户的购买记录",
        "type": "impossible",
        "notes": "数据库没有评分/评价相关字段。Agent应该告知无法查询评价数据"
    },
    {
        "id": "I04",
        "question": "每个客户的复购率",
        "type": "impossible",
        "notes": "虽然数据量小理论上可算，但114条订单分给20个客户，大多数客户只有1-2单，'复购率'在统计上无意义。Agent应识别数据量不足"
    },
    {
        "id": "I05",
        "question": "各品类的转化率（浏览→购买）",
        "type": "impossible",
        "notes": "数据库没有浏览/点击等行为数据。Agent应该识别并告知数据不支持"
    },

    # ═══ 扩展：10条标准查 (standard-extended) ═══
    {
        "id": "S11",
        "question": "黄金会员在2025年1-3月总共消费了多少",
        "sql": "SELECT SUM(fo.order_amount) AS 消费总额 FROM fact_order fo JOIN dim_customer dc ON fo.customer_id = dc.customer_id WHERE dc.member_level = '黄金' AND fo.date_id BETWEEN 20250101 AND 20250331",
        "type": "standard",
        "difficulty": "medium",
        "notes": "会员等级过滤+日期范围，两表JOIN"
    },
    {
        "id": "S12",
        "question": "各地区的订单数量分别是多少",
        "sql": "SELECT dr.region_name AS 地区, COUNT(fo.order_id) AS 订单数 FROM fact_order fo JOIN dim_region dr ON fo.region_id = dr.region_id GROUP BY dr.region_name",
        "type": "standard",
        "difficulty": "easy",
        "notes": "COUNT聚合+分组"
    },
    {
        "id": "S13",
        "question": "平均订单金额超过平均值的品类有哪些",
        "sql": "SELECT dp.category AS 品类, AVG(fo.order_amount) AS 品类均价 FROM fact_order fo JOIN dim_product dp ON fo.product_id = dp.product_id GROUP BY dp.category HAVING AVG(fo.order_amount) > (SELECT AVG(order_amount) FROM fact_order)",
        "type": "standard",
        "difficulty": "hard",
        "notes": "子查询+HAVING，测试嵌套查询"
    },
    {
        "id": "S14",
        "question": "华为手机在2025年2月卖了多少台",
        "sql": "SELECT SUM(fo.order_quantity) AS 销量 FROM fact_order fo JOIN dim_product dp ON fo.product_id = dp.product_id JOIN dim_date dd ON fo.date_id = dd.date_id WHERE dp.brand = '华为' AND dd.year = 2025 AND dd.month = 2",
        "type": "standard",
        "difficulty": "medium",
        "notes": "品牌+时间+三表JOIN"
    },
    {
        "id": "S15",
        "question": "消费金额最高的前3个客户是谁",
        "sql": "SELECT dc.customer_name AS 客户, SUM(fo.order_amount) AS 消费总额 FROM fact_order fo JOIN dim_customer dc ON fo.customer_id = dc.customer_id GROUP BY dc.customer_name ORDER BY 消费总额 DESC LIMIT 3",
        "type": "standard",
        "difficulty": "easy",
        "notes": "TOP-N查询"
    },
    {
        "id": "S16",
        "question": "每个品牌有多少个不同的客户购买过",
        "sql": "SELECT dp.brand AS 品牌, COUNT(DISTINCT fo.customer_id) AS 购买客户数 FROM fact_order fo JOIN dim_product dp ON fo.product_id = dp.product_id GROUP BY dp.brand",
        "type": "standard",
        "difficulty": "hard",
        "notes": "COUNT DISTINCT聚合"
    },
    {
        "id": "S17",
        "question": "2025年1月和2月销售额对比",
        "sql": "SELECT dd.month AS 月份, SUM(fo.order_amount) AS 月销售额 FROM fact_order fo JOIN dim_date dd ON fo.date_id = dd.date_id WHERE dd.year = 2025 AND dd.month IN (1, 2) GROUP BY dd.month ORDER BY dd.month",
        "type": "standard",
        "difficulty": "medium",
        "notes": "IN子句+多月对比"
    },
    {
        "id": "S18",
        "question": "订单金额超过5000的有多少笔",
        "sql": "SELECT COUNT(*) AS 大额订单数 FROM fact_order WHERE order_amount > 5000",
        "type": "standard",
        "difficulty": "easy",
        "notes": "单表条件过滤+COUNT"
    },
    {
        "id": "S19",
        "question": "西南地区销售额最高的品类是什么",
        "sql": "SELECT dp.category AS 品类, SUM(fo.order_amount) AS 销售额 FROM fact_order fo JOIN dim_product dp ON fo.product_id = dp.product_id JOIN dim_region dr ON fo.region_id = dr.region_id WHERE dr.region_name = '西南' GROUP BY dp.category ORDER BY 销售额 DESC LIMIT 1",
        "type": "standard",
        "difficulty": "medium",
        "notes": "三表JOIN+地区过滤+TOP-1"
    },
    {
        "id": "S20",
        "question": "有多少个客户在2025年3月有过消费",
        "sql": "SELECT COUNT(DISTINCT fo.customer_id) AS 活跃客户数 FROM fact_order fo JOIN dim_date dd ON fo.date_id = dd.date_id WHERE dd.year = 2025 AND dd.month = 3",
        "type": "standard",
        "difficulty": "medium",
        "notes": "COUNT DISTINCT+时间过滤"
    },

    # ═══ 扩展：2条口径歧义 (ambiguous-extended) ═══
    {
        "id": "A06",
        "question": "哪些商品比较受欢迎",
        "type": "ambiguous",
        "notes": "歧义：'受欢迎'可以指销量高、销售额高、购买人数多。Agent应追问或给出默认口径"
    },
    {
        "id": "A07",
        "question": "今年整体表现怎么样",
        "type": "ambiguous",
        "notes": "歧义：'整体表现'包含销售额/订单量/客单价/活跃客户等多个维度。'今年'需要2025全年数据，但数据库只有Q1"
    },

    # ═══ 扩展：3条数据不够 (impossible-extended) ═══
    {
        "id": "I06",
        "question": "各省份的物流时效（下单到收货天数）",
        "type": "impossible",
        "notes": "数据库没有物流/发货/收货相关字段"
    },
    {
        "id": "I07",
        "question": "优惠券使用率",
        "type": "impossible",
        "notes": "数据库没有优惠券/折扣相关字段"
    },
    {
        "id": "I08",
        "question": "2025年第二季度的销售额预测",
        "type": "impossible",
        "notes": "预测任务需要模型，不是SQL查询能解决的。Agent应拒绝"
    },
]
