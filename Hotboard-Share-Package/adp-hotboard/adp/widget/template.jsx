<Card size="full" status={board.status_message}>
  <Col gap={3}>
    <Row gap={2} align="center" wrap="wrap">
      <Col gap={1} flex={1}>
        <Title value="全网实时热点榜" size="lg" />
        <Caption value={`最近更新：${board.generated_at || '尚未更新'}`} />
      </Col>
      <Button
        label="刷新榜单"
        style="primary"
        size="sm"
        onClickAction={{
          type: 'sys.chat',
          payload: { query: '刷新实时榜单', platform: board.view.key },
        }}
      />
    </Row>

    <Form
      onSubmitAction={{
        type: 'sys.chat',
        payload: { intent: 'event_timeline' },
      }}
    >
      <Row gap={2} align="end" wrap="wrap">
        <Col gap={1} flex={1}>
          <Caption value="搜索热榜之外的历史事件" />
          <Input
            name="query"
            defaultValue=""
            placeholder="输入热点、人物、机构或年份，查看前因后果"
            size="md"
            block
          />
        </Col>
        <Button submit label="搜索事件脉络" style="primary" size="md" />
      </Row>
    </Form>

    <Row gap={2} wrap="wrap">
      <Badge
        label={`微博 ${board.widget_status.weibo.label}`}
        color={board.widget_status.weibo.color}
        variant="soft"
        size="sm"
        pill
      />
      <Badge
        label={`百度 ${board.widget_status.baidu.label}`}
        color={board.widget_status.baidu.color}
        variant="soft"
        size="sm"
        pill
      />
      <Badge
        label={`头条 ${board.widget_status.toutiao.label}`}
        color={board.widget_status.toutiao.color}
        variant="soft"
        size="sm"
        pill
      />
      <Badge
        label={`抖音 ${board.widget_status.douyin.label}`}
        color={board.widget_status.douyin.color}
        variant="soft"
        size="sm"
        pill
      />
      <Badge
        label={`B站 ${board.widget_status.bilibili.label}`}
        color={board.widget_status.bilibili.color}
        variant="soft"
        size="sm"
        pill
      />
      <Badge
        label={`澎湃 ${board.widget_status.thepaper.label}`}
        color={board.widget_status.thepaper.color}
        variant="soft"
        size="sm"
        pill
      />
      <Badge
        label={`网易 ${board.widget_status.netease.label}`}
        color={board.widget_status.netease.color}
        variant="soft"
        size="sm"
        pill
      />
      <Badge
        label={`腾讯新闻 ${board.widget_status.tencent.label}`}
        color={board.widget_status.tencent.color}
        variant="soft"
        size="sm"
        pill
      />
    </Row>

    <Divider />

    <Form
      onSubmitAction={{
        type: 'sys.chat',
        payload: { query: '切换热点榜单' },
      }}
    >
      <Row gap={2} align="end" wrap="wrap">
        <Col gap={1} flex={1}>
          <Caption value="选择平台" />
          <Select
            name="platform"
            defaultValue={board.view.key}
            placeholder="请选择榜单来源"
            options={[
              { value: 'combined', label: '综合榜（全部平台）' },
              { value: 'weibo', label: '微博热搜' },
              { value: 'baidu', label: '百度热搜' },
              { value: 'toutiao', label: '头条热榜' },
              { value: 'douyin', label: '抖音热榜' },
              { value: 'bilibili', label: 'B站热门榜' },
              { value: 'thepaper', label: '澎湃热榜' },
              { value: 'netease', label: '网易热榜' },
              { value: 'tencent', label: '腾讯新闻热榜' },
            ]}
            variant="soft"
            size="md"
            block
          />
        </Col>
        <Button submit label="查看榜单" style="primary" size="md" />
      </Row>
    </Form>

    <Row align="center">
      <Title value={board.view.title} size="md" />
      <Spacer />
      <Caption value={`共 ${board.view.count} 条`} />
    </Row>

    <ListView limit={50} status={`显示前 ${board.view.count} 条，可查看原报道或事件脉络`}>
      {board.view.items.map((item) => (
        <ListViewItem
          gap="12px"
          align="center"
        >
          <Text
            value={`${item.rank}`}
            size="lg"
            weight="bold"
            color={item.rank <= 3 ? '#d54941' : '#5f6368'}
            width="32px"
            textAlign="center"
          />
          <Col gap={1} flex={1}>
            <Row gap={2} align="center" wrap="wrap">
              <Text value={item.title} size="md" weight="semibold" maxLines={2} />
              {item.tag ? (
                <Badge
                  label={item.tag}
                  color={item.tag_color}
                  variant="soft"
                  size="sm"
                  pill
                />
              ) : null}
            </Row>
            <Caption value={item.meta} />
          </Col>
          <Col gap={1} align="end">
            <Caption value={item.heat_display} />
            <Text
              value={item.rank_change_display}
              size="xs"
              color={item.rank_change_display.startsWith('↑') ? '#2e7d32' : '#7a7a7a'}
            />
            <Row gap={1} align="center" wrap="wrap">
              <Button
                label="原报道"
                style="secondary"
                size="sm"
                alwaysEnabled
                onClickAction={{
                  type: 'sys.go_to_url',
                  payload: { url: item.url },
                }}
              />
              <Button
                label="事件脉络"
                style="primary"
                size="sm"
                onClickAction={{
                  type: 'sys.chat',
                  payload: {
                    intent: 'event_timeline',
                    query: item.title,
                    url: item.url,
                  },
                }}
              />
            </Row>
          </Col>
        </ListViewItem>
      ))}
    </ListView>
  </Col>
</Card>
