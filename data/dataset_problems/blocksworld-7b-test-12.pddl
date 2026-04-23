

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(ontable b1)
(on b2 b7)
(on b3 b6)
(on b4 b1)
(ontable b5)
(on b6 b4)
(on b7 b3)
(clear b2)
(clear b5)
)

(:goal
(and
(on b1 b5)
(on b3 b1)
(on b4 b7)
(on b5 b4)
(on b6 b3))
)
)


