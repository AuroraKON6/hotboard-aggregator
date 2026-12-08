<Card size="full" status="暂时无法生成事件脉络">
  <Col gap={3}>
    <Title value="没有找到足够的可核验来源" size="md" />
    <Text value={error.message} color="secondary" />
    <Form
      onSubmitAction={{
        type: 'sys.chat',
        payload: { intent: 'event_timeline' },
      }}
    >
      <Col gap={2}>
        <Input
          name="query"
          defaultValue={error.query}
          placeholder="缩短关键词，或加入年份后重试"
          size="md"
          block
        />
        <Button submit label="重新搜索" style="primary" size="md" />
      </Col>
    </Form>
    <Caption value="系统不会为缺少来源的事件编造前因后果。" />
  </Col>
</Card>
