<Card size="full" status={timeline.status_message}>
  <Col gap={3}>
    <Form
      onSubmitAction={{
        type: 'sys.chat',
        payload: { intent: 'event_timeline' },
      }}
    >
      <Row gap={2} align="end" wrap="wrap">
        <Col gap={1} flex={1}>
          <Caption value="继续搜索其他事件" />
          <Input
            name="query"
            defaultValue=""
            placeholder="输入热点、人物、机构或历史年份"
            size="md"
            block
          />
        </Col>
        <Button submit label="搜索" style="primary" size="md" />
      </Row>
    </Form>

    <Divider />
    <Col gap={1}>
      <Title value={timeline.title} size="lg" />
      <Text value={timeline.brief} color="secondary" />
      <Row gap={2} wrap="wrap">
        <Badge
          label={`${timeline.source_count} 条可核验来源`}
          color="primary"
          variant="soft"
          pill
        />
        {timeline.date_range ? (
          <Badge label={timeline.date_range} color="secondary" variant="soft" pill />
        ) : null}
      </Row>
    </Col>

    {timeline.context_status !== 'ok' ? (
      <Card size="sm" background="#fff8e6" status="证据提示">
        <Text value={timeline.context_note} color="#8a5a00" />
      </Card>
    ) : null}

    <Title value="事件脉络" size="md" />
    <ListView limit={12} status="按报道/事件时间从新到旧排列">
      {timeline.nodes.map((node, index) => (
        <ListViewItem gap="12px" align="start">
          <Col gap={0} align="center" width="24px">
            <Text value="○" color="#4f6ef7" size="md" textAlign="center" />
            <Text
              value={index < timeline.nodes.length - 1 ? '│' : ' '}
              color="#aebcff"
              size="lg"
              textAlign="center"
            />
          </Col>
          <Col gap={2} flex={1}>
            <Row gap={2} align="center" wrap="wrap">
              <Caption value={node.date_label} />
              {index === 0 ? (
                <Badge label="新" color="danger" variant="soft" size="sm" pill />
              ) : null}
              <Badge label={node.phase_label} color={node.phase_color} variant="soft" pill />
            </Row>
            <Text value={node.title} size="md" weight="semibold" maxLines={3} />
            {node.snapshot_url ? (
              <Image
                src={node.snapshot_url}
                alt={`${node.title}的报道快照`}
                width="100%"
                maxHeight="220px"
                fit="cover"
                radius="8px"
                frame
              />
            ) : null}
            {node.summary ? <Text value={node.summary} size="sm" color="secondary" /> : null}
            {node.rationale ? (
              <Caption value={`为什么相关：${node.rationale}`} />
            ) : null}
            <Row gap={2} align="center" wrap="wrap">
              <Caption value={`${node.source_count} 个来源`} />
              <Button
                label="查看原报道"
                style="secondary"
                size="sm"
                alwaysEnabled
                onClickAction={{
                  type: 'sys.go_to_url',
                  payload: { url: node.url },
                }}
              />
            </Row>
          </Col>
        </ListViewItem>
      ))}
    </ListView>
    <Caption value="时间先后不等于因果；“导火索/结果”仅在来源摘要明确支持时使用。" />
  </Col>
</Card>
